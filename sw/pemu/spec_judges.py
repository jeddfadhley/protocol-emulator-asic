"""Parametric timing judges: every shipped program that drives pins, against
the timing limits its protocol publishes.

sigrok's decoders are lenient: "decoded" is not "conformant". This tool
gives each of the 48 shipped programs that write a pin (the list the timing
tool's `writes_pins` gives, sw/tests/TIMING-ALL72.md) one of three verdicts:

  within   every checked limit holds in every configuration we document or test (50 MHz);
  OUT      at least one checked limit is broken (by how much is listed);
  N/A      no public timing specification governs the waveform, or none we
           could read in a primary or reputable source (reason listed).

Each judge runs the program on the Python model (cycle-exact), records the
pins on every clock, measures each limited parameter (min and max over the
scenario) and compares it with a limit that names its document and section.
Most judges come from pemu.spec_audit (docs/spec-audit.md); this module adds
judges for the programs the audit did not cover, a clock-ratio sweep, and
negative controls: each judge is run again on a deliberately perturbed
trace (a shortened low, a wrong bit time, data moved onto the clock edge)
and must then fail.

    cd sw
    python3 -m pemu.spec_judges --doc ../docs/spec-judges.md   # all, with controls
    python3 -m pemu.spec_judges --only smbus_pec mdio          # some programs
    python3 -m pemu.spec_judges --no-controls

A limit marked "unverified" was not found in a document we could read; it
is measured and shown but never decides a verdict.
"""

import argparse
import json
import math
import sys
from dataclasses import dataclass

from . import spec_audit as sa
from .host import EngineConfig
from .model import A_PIN_SET
from .spec_audit import OE, UI, Limit, Row, div_rate, edges, inner_runs, program, runs

CLOCK = 50e6

# ----- documents (in addition to pemu.spec_audit.DOCS) ------------------------------

DOCS = dict(sa.DOCS)
DOCS.update({
    "SMBUS31": "System Management Bus (SMBus) Specification Version 3.1 (SBS-IF, 19 Mar 2018)",
    "LAN8720A": "SMSC/Microchip LAN8720A/LAN8720Ai datasheet, Revision 1.4 (08-23-12), section 5.5.5 "
                "(states that its SMI timing adheres to IEEE 802.3 clause 22, which is not public)",
    "VISHAY-IRDA": "Vishay 82513 Rev. 1.4 (20 Sep 2006), Infrared Data Communication According to "
                   "IrDA Standard, Part 1: Physical Layer (restates the IrDA SIR physical layer "
                   "specification, whose own site is gone)",
    "AM2302": "Aosong AM2302/DHT22 datasheet (distributor copy, cdn-shop.adafruit.com)",
    "MP34DT01": "ST MP34DT01-M datasheet, DocID026514 Rev 3 (Sep 2014)",
    "DMT": "VESA and Industry Standards and Guidelines for Computer Display Monitor Timing (DMT), "
           "Version 1.0 Rev. 13 (8 Feb 2013). 640 x 480 at 60 Hz is listed there as an industry "
           "timing 'for reference only'",
    "AVR319": "Microchip AVR319, Using the USI Module for SPI Communication, section 3 "
              "(SPI data modes)",
    "SD-SIMPL": "SD Association, Physical Layer Simplified Specification. Version 9.10 (2023) "
                "removes the default-speed bus timing values from Table/Section 6.6.6; the numbers "
                "used here are the widely quoted Version 2.00 values, which we could not read",
})


@dataclass
class JLimit(Limit):
    verified: bool = True


def U(param, lo, hi, unit, doc, where, note=""):
    """An unverified limit: measured and shown, never decides a verdict."""
    return JLimit(param, lo, hi, unit, doc, where, note, verified=False)


def verified(lim):
    return getattr(lim, "verified", True)


# ----- the 48 pin-driving programs -------------------------------------------------

PIN_PROGRAMS = (
    "can_rx", "can_rx_line", "can_tx", "dac", "dali", "dht22", "drums", "dshot", "edges",
    "eth_tx", "eth_tx_fcs", "hdlc_tx", "i2c_master", "i2c_stream", "i2s", "irda_tx",
    "irda_tx_min", "jtag", "lin", "mdio", "onewire", "pdm_mic", "prbs_tx", "ps2_host",
    "qspi_read", "reflex", "replay", "replay_ir", "sd_cmd", "smbus_pec", "spi_device",
    "spi_fast", "spi_master", "swd", "synth", "tone", "uart_tx", "uart_tx_min", "usb_ls_dev",
    "usb_ls_hid", "usb_ls_tx", "vga_car", "vga_pixels", "vga_plasma", "vga_scene", "vga_sync",
    "ws2812", "ws2812_bridge",
)


def pin_programs_from_files():
    """The same list, recomputed from sw/programs with the timing tool's own
    rule (pemu.timing.analyse: side-set, or an OUT/MOV/SET to pins or pindirs)."""
    import glob
    import os
    from .timing import load_shipped, own_groups
    out = []
    for path in sorted(glob.glob(os.path.join(sa.PROGRAMS, "*.pasm"))):
        p = load_shipped(path)
        if p.side_count or any(own_groups(w) for w in p.code):
            out.append(os.path.splitext(os.path.basename(path))[0])
    return tuple(out)


NA = {
    "dac": "1-bit sigma-delta audio into an RC filter. No standard governs the bit stream's timing.",
    "drums": "Audio: the pin timing is the sound (class D in TIMING-ALL72). No protocol.",
    "edges": "Plays host-given edge intervals: the timing is the data. No protocol.",
    "synth": "Audio synthesiser: the timing is the sound. No protocol.",
    "tone": "Square-wave tone: the timing is the sound. No protocol.",
    "replay": "Replays a recorded waveform: its timing is the recording's. No protocol of its own.",
    "replay_ir": "Replays a recorded IR waveform: its timing is the recording's. No protocol of its own.",
    "reflex": "Pin-to-pin reflex for the latency bench. A Chronium test program, no protocol.",
    "prbs_tx": "PRBS test pattern. ITU-T O.150 defines the sequence, not a bit time or edge timing.",
    "dshot": "DShot has no published specification. The bit times (e.g. DShot600 T1H 1.25 us) come "
             "from flight-controller firmware and hobby write-ups, which give no tolerances.",
    "ps2_host": "IBM's PS/2 Hardware Interface Technical Reference is only a scanned image we could "
                "not read. Secondary pages are not the specification (see spec-audit.md).",
    "sd_cmd": "SD over SPI: the public Simplified Specification (v9.10) removes the bus timing "
              "values (section 6.6.6). The limits checked below are unverified and decide nothing.",
}


# ----- trace perturbation (negative controls) --------------------------------------

_PERTURB = None


class _PRec:
    """pemu.spec_audit.Rec, but `.s` returns the trace through _PERTURB."""

    def __init__(self, bench):
        self.b, self._raw, self._same = bench, [], {}

    def step(self, wires):
        v = wires & 0xFFFF | (self.b.ui_drive & 0xFF) << 16 | (self.b.core.pin_oe & 0xFF) << 24
        self._raw.append(self._same.setdefault(v, v))

    @property
    def s(self):
        return _PERTURB(self._raw) if _PERTURB else self._raw


def _clear_caches():
    sa._TRACES.clear()
    sa._WS_CACHE.clear()
    sa._BRIDGE_CACHE.clear()


def run_perturbed(judge, clock, fn):
    """Run a judge with every recorded trace passed through fn."""
    global _PERTURB
    old = sa.Rec
    _clear_caches()
    sa.Rec, _PERTURB = _PRec, fn
    try:
        return judge.run(clock)
    finally:
        sa.Rec, _PERTURB = old, None
        _clear_caches()


def _bitset(v, bit, level):
    return v | (1 << bit) if level else v & ~(1 << bit)


def p_scale(f):
    """Time-scale the whole trace by f (f > 1: everything slower)."""
    def fn(s):
        n = int(len(s) * f)
        return [s[min(len(s) - 1, int(i / f))] for i in range(n)]
    fn.text = f"time scaled by {f:g}"
    return fn


def p_move(bit, rising, k, text=None):
    """Delay (k > 0) every rising (or falling) edge of `bit` by k samples,
    capped one sample before the next edge."""
    def fn(s):
        s = list(s)
        es = edges(s, bit)
        for j, (i, v) in enumerate(es):
            if v != int(rising):
                continue
            nxt = es[j + 1][0] if j + 1 < len(es) else len(s)
            for t in range(i, min(i + k, nxt - 1)):
                s[t] = _bitset(s[t], bit, 1 - v)
        return s
    fn.text = text or f"{'rising' if rising else 'falling'} edges of trace bit {bit} delayed {k} clocks"
    return fn


def p_shift(bit, k, text=None):
    """Delay the whole waveform of `bit` by k samples."""
    def fn(s):
        return [_bitset(v, bit, (s[max(0, i - k)] >> bit) & 1) for i, v in enumerate(s)]
    fn.text = text or f"trace bit {bit} delayed {k} clocks"
    return fn


def p_align(data, clk, rising=True, text=None):
    """Move every edge of `data` to the next active edge of `clk`: the data
    then changes on the sampling edge (set-up or hold of zero)."""
    def fn(s):
        s = list(s)
        ce = [i for i, v in edges(s, clk) if v == int(rising)]
        de = edges(s, data)
        j = 0
        for i, v in de:
            while j < len(ce) and ce[j] < i:
                j += 1
            if j == len(ce):
                break
            for t in range(i, ce[j]):
                s[t] = _bitset(s[t], data, 1 - v)
        return s
    fn.text = text or f"every edge of trace bit {data} moved onto the next sampling edge of bit {clk}"
    return fn


def p_force(bit, level, frac, n, text=None):
    """Force `bit` to `level` for n samples starting at fraction frac of the trace."""
    def fn(s):
        s = list(s)
        a = int(len(s) * frac)
        for t in range(a, min(len(s), a + n)):
            s[t] = _bitset(s[t], bit, level)
        return s
    fn.text = text or f"trace bit {bit} forced to {level} for {n} clocks"
    return fn


def p_fill_longest(bit, level, text=None):
    """Break the longest run of `level` on `bit` with a one-clock glitch in its middle."""
    def fn(s):
        s = list(s)
        r = [x for x in runs(s, bit) if x[0] == level]
        if not r:
            return s
        lv, st, n = max(r, key=lambda x: x[2])
        mid = st + n // 2
        for t in range(mid, mid + 4):
            s[t] = _bitset(s[t], bit, 1 - level)
        return s
    fn.text = text or f"the longest {level}-run of trace bit {bit} broken in the middle"
    return fn


# ----- judges ----------------------------------------------------------------------

@dataclass
class Judge:
    program: str
    setting: str
    title: str
    spec: str
    limits: list
    run: object                 # clock -> (config text, {param: [values]})
    control: tuple = None       # (perturbation fn, {params that must fail})
    shipped: bool = True        # counted in the verdict (every documented or tested configuration is)
    origin: str = "new"         # "audit" (pemu.spec_audit) or "new"
    notes: str = ""


JUDGES = []


def judge(program_name, setting, title, spec, limits, control=None, shipped=True, notes=""):
    def deco(fn):
        JUDGES.append(Judge(program_name, setting, title, spec, limits, fn, control, shipped, "new", notes))
        return fn
    return deco


# ---- the audit's cases (50 MHz), with their controls ----

def _audit_controls():
    from . import scenarios as sc
    from . import scenarios_ext as ext
    from .more import hdlc as mh
    from .more import i2s as mi
    from .more import jtag as mj
    from .more import dali as md
    from .more import lin as ml
    from .more import limits as mlim
    return {
        ("i2c_master", "Standard-mode 100 kHz"): (p_scale(0.85), {"fSCL", "tLOW"}),
        ("i2c_master", "Fast-mode 400 kHz"): (p_scale(0.85), {"fSCL", "tLOW"}),
        ("i2c_stream", "Standard-mode 100 kHz"): (p_scale(0.85), {"fSCL"}),
        ("i2c_stream", "Fast-mode 400 kHz"): (p_scale(0.85), {"fSCL"}),
        ("uart_tx", "115200 baud"): (p_scale(1.02), {"bit rate error"}),
        ("uart_tx", "9600 baud"): (p_scale(1.02), {"bit rate error"}),
        ("uart_tx_min", "115200 baud"): (p_scale(1.02), {"bit rate error"}),
        ("uart_tx_min", "9600 baud"): (p_scale(1.02), {"bit rate error"}),
        ("uart_tx", "stacked check: host-paced"): (p_scale(0.9), {"stop bits (no parity)"}),
        ("uart_tx", "frame by DMA (no host pacing)"): (
            p_force(sa.UART_PIN, 1, 0.2, int(2.5 * 11 * 8 * 326),
                    "the UART line held high for 2.5 characters inside the first frame"),
            {"inter-character silence"}),
        ("ws2812", "WS2812B V5 limits"): (p_scale(1.3), {"T0H"}),
        ("ws2812", "earlier WS2812B limits"): (p_scale(1.3), {"T1L"}),
        ("ws2812_bridge", "WS2812B V5 limits"): (p_scale(1.3), {"T0H"}),
        ("ws2812_bridge", "earlier WS2812B limits"): (p_scale(1.3), {"T1L"}),
        ("onewire", "standard speed"): (p_scale(0.8), {"tLOW0", "slot period"}),
        ("can_tx", "1 Mbit/s"): (p_scale(1.03), {"bit rate error"}),
        ("can_tx", "500 kbit/s"): (p_scale(1.03), {"bit rate error"}),
        ("usb_ls_tx", "1.5 Mbit/s"): (p_scale(1.03), {"data rate"}),
        ("usb_ls_dev", "enumeration"): (p_scale(1.03), {"data rate"}),
        ("dali", "1200 bit/s"): (p_scale(1.2), {"half bit (Te)", "bit rate"}),
        ("lin", "19200 baud"): (p_scale(1.03), {"bit rate error"}),
        ("i2s", "48.8 kHz stereo"): (p_shift(mi.SD, int(0.4 * mi.BIT_CLOCKS),
                                                    "SD delayed 0.4 bit-clock period"), {"SD set-up / T"}),
        ("hdlc_tx", "2.5 Mbit/s"): (p_force(mh.DATA, 1, 0.35, 8 * mh.SIM_BIT,
                                            "DATA forced high for 8 bit times inside the traffic"),
                                    {"1s in a row inside a frame"}),
        ("jtag", "6.25 MHz TCK"): (p_align(mj.TDI, mj.TCK), {"TDI hold after TCK rise"}),
        ("swd", "SWCLK = clock / 8"): (p_fill_longest(ext.SWDIO, 1, "SWDIO pulled low for 4 clocks in "
                                                                     "the middle of the line reset"),
                                       {"line reset (SWDIO high)"}),
        ("spi_master", "SCK = clock / 4"): (p_align(sc.MOSI, sc.SCK), {"tCHDX (MOSI hold)"}),
        ("spi_fast", "SCK = clock / 2"): (p_align(mlim.MOSI, mlim.SCK), {"tCHDX (MOSI hold)"}),
    }


def _add_audit_judges():
    ctl = _audit_controls()
    from . import spec_audit
    for key, p in spec_audit.PROTOCOLS.items():
        if key == "eth":                      # replaced by eth_link below (a Rec trace)
            continue
        for c in p["cases"]:
            if c.proposed or c.program not in PIN_PROGRAMS or CLOCK not in c.clocks:
                continue
            shipped = True        # every documented configuration counts (the Modbus DMA frame too)
            control = ctl.get((c.program, c.setting))
            JUDGES.append(Judge(c.program, c.setting, p["title"], p["spec"], list(c.limits), c.run,
                                control, shipped, "audit", p["notes"]))


_add_audit_judges()
# ---- helpers ----

def setup_hold_any(s, clk, data, oe=None, active=1):
    """As spec_audit.setup_hold, counting a data edge when the chip drove the
    pin on either side of it (oe: trace bit of the output enable)."""
    ce = [i for i, v in edges(s, clk) if v == active]
    de = [i for i, v in edges(s, data)
          if oe is None or (s[i] >> oe) & 1 or (s[i - 1] >> oe) & 1]
    out_s, out_h = [], []
    j = 0
    for c in ce:
        while j < len(de) and de[j] < c:
            j += 1
        if j > 0:
            out_s.append(c - de[j - 1])
        if j < len(de):
            out_h.append(de[j] - c)
    return out_s, out_h


def bursts(s, clk, gap):
    """Periods, highs and lows of `clk` inside bursts (runs shorter than gap)."""
    r = inner_runs(s, clk)
    hi = [n for lv, st, n in r if lv == 1 and n < gap]
    lo = [n for lv, st, n in r if lv == 0 and n < gap]
    rises = [i for i, v in edges(s, clk) if v == 1]
    per = [b - a for a, b in zip(rises, rises[1:]) if b - a < 2 * gap]
    return per, hi, lo


# =====================================================================================
# SMBus (smbus_pec), SMBus 3.1 Table 2, 100 kHz class
# =====================================================================================

def _smbus_limits():
    T = "Table 2 (AC specifications), 100 kHz class"
    return [
        JLimit("fSMB", 10, 100, "kHz", "SMBUS31", T + ", note 1", "every SCL period inside a transfer"),
        JLimit("tBUF", 4.7, None, "us", "SMBUS31", T),
        JLimit("tHD;STA", 4.0, None, "us", "SMBUS31", T),
        JLimit("tSU;STA", 4.7, None, "us", "SMBUS31", T),
        JLimit("tSU;STO", 4.0, None, "us", "SMBUS31", T),
        JLimit("tHD;DAT", 0, None, "us", "SMBUS31", T + ", note 2"),
        JLimit("tSU;DAT", 250, None, "ns", "SMBUS31", T),
        JLimit("tLOW", 4.7, None, "us", "SMBUS31", T),
        JLimit("tHIGH", 4.0, 50, "us", "SMBUS31", T + ", note 4"),
    ]


@judge("smbus_pec", "100 kHz class", "SMBus controller with PEC", "SMBUS31", _smbus_limits(),
       control=(p_scale(0.85), {"fSMB", "tLOW"}),
       notes="The SMBus timing table matches UM10204 Standard-mode except for two limits: SCL may "
             "not run below 10 kHz or stay high longer than 50 us inside a transfer. CLKDIV is "
             "the header's rule (a bit >= 10 ticks) for 100 kHz, 49 at 50 MHz. The scenario is "
             "pemu.more.limits.smbus_pec (Read Word, Write Word, Read Word, all with PEC), "
             "run at that CLKDIV instead of the test's fast CLKDIV 1.")
def smbus_run(clock):
    from .more import limits as ml
    div = sa.div_max(clock, 10, 100e3)
    orig = ml.smbus_cfg

    def cfg():
        c = orig()
        c.clkdiv = div
        return c
    ml.smbus_cfg = cfg
    try:
        s = sa.record(ml.smbus_pec, clock)
    finally:
        ml.smbus_cfg = orig
    m = sa.i2c_measure(s, ml.SDA, ml.SCL, clock)
    m["fSMB"] = m.pop("fSCL")
    return f"CLKDIV {div} (one bit >= 10 ticks: header formula); Read/Write Word with PEC", m


# =====================================================================================
# MDIO (mdio), IEEE 802.3 clause 22 as restated by the LAN8720A datasheet
# =====================================================================================

@judge("mdio", "MDC 2.5 MHz", "MDIO station manager (IEEE 802.3 clause 22)", "LAN8720A", [
    JLimit("tclkp (MDC period)", 400, None, "ns", "LAN8720A", "Table 5.12 SMI Timing Values"),
    JLimit("tclkh (MDC high)", 160, None, "ns", "LAN8720A", "Table 5.12 SMI Timing Values"),
    JLimit("tclkl (MDC low)", 160, None, "ns", "LAN8720A", "Table 5.12 SMI Timing Values"),
    JLimit("tsu (MDIO set-up to MDC rise)", 10, None, "ns", "LAN8720A", "Table 5.12 SMI Timing Values",
           "edges the chip drives"),
    JLimit("tihold (MDIO hold after MDC rise)", 10, None, "ns", "LAN8720A", "Table 5.12 SMI Timing Values",
           "edges the chip drives"),
], control=(None, {"tihold (MDIO hold after MDC rise)"}),
    notes="IEEE 802.3 is not public; the LAN8720A datasheet restates the clause 22 limits and says "
          "its SMI timing adheres to IEEE 802.3. The read side (PHY output valid 300 ns after MDC "
          "rises, sampled at the next rise) is inside the chip and not on a pin. Scenario: "
          "pemu.more.mdio.mdio, at the shipped CLKDIV 4.")
def mdio_run(clock):
    from .more import mdio as mm
    s = sa.record(mm.mdio, clock)
    ns = 1e9 / clock
    per, hi, lo = bursts(s, mm.MDC, 40)
    st, hd = setup_hold_any(s, mm.MDC, mm.MDIO, OE(mm.MDIO))
    return (f"CLKDIV {mm.CLKDIV} (MDC {clock / (4 * 5) / 1e6:.2f} MHz); two PHYs, reads and writes",
            {"tclkp (MDC period)": [x * ns for x in per], "tclkh (MDC high)": [x * ns for x in hi],
             "tclkl (MDC low)": [x * ns for x in lo],
             "tsu (MDIO set-up to MDC rise)": [x * ns for x in st],
             "tihold (MDIO hold after MDC rise)": [x * ns for x in hd]})


# =====================================================================================
# Quad-SPI read (qspi_read), W25Q128JV
# =====================================================================================

@judge("qspi_read", "25 MHz SCK", "Quad-SPI flash read (0x6B)", "W25Q128JV", [
    JLimit("SCK frequency", None, 104, "MHz", "W25Q128JV", "9.6 AC Electrical Characteristics (FR, 2.7-3.0 V)"),
    JLimit("tCLH", 0.45 * 1e3 / 104, None, "ns", "W25Q128JV",
           "9.6 AC Electrical Characteristics, note 1 (>= 45% of 1/FR)"),
    JLimit("tCLL", 0.45 * 1e3 / 104, None, "ns", "W25Q128JV",
           "9.6 AC Electrical Characteristics, note 1 (>= 45% of 1/FR)"),
    JLimit("tDVCH (IO0 set-up)", 1, None, "ns", "W25Q128JV", "9.6 AC Electrical Characteristics",
           "command and address bits the chip drives"),
    JLimit("tCHDX (IO0 hold)", 2, None, "ns", "W25Q128JV", "9.6 AC Electrical Characteristics"),
], control=(None, {"tCHDX (IO0 hold)"}),
    notes="CS is the host's (not the program's), so tSLCH and tSHSL are not judged. The flash's "
          "output delay (tCLQV) meets the program's fixed 2-period sampling lag inside the chip, "
          "not on a pin. Scenario: pemu.more.limits.qspi, CLKDIV 0.")
def qspi_run(clock):
    from .more import limits as ml
    s = sa.record(ml.qspi, clock)
    ns = 1e9 / clock
    per, hi, lo = bursts(s, ml.SCK, 8)
    st, hd = setup_hold_any(s, ml.SCK, ml.IO[0], OE(ml.IO[0]))
    return "CLKDIV 0 (SCK = clock / 2); reads of 255 and 7 bytes", {
        "SCK frequency": [clock / p / 1e6 for p in per], "tCLH": [x * ns for x in hi],
        "tCLL": [x * ns for x in lo], "tDVCH (IO0 set-up)": [x * ns for x in st],
        "tCHDX (IO0 hold)": [x * ns for x in hd]}


# =====================================================================================
# SD command over SPI (sd_cmd): limits unverified
# =====================================================================================

@judge("sd_cmd", "SPI mode, CLKDIV 1", "SD card command (SPI mode)", "SD-SIMPL", [
    U("fPP (SCK)", None, 25, "MHz", "SD-SIMPL", "6.6.6 Bus Timing (Default), values not in v9.10"),
    U("tWH (SCK high)", 10, None, "ns", "SD-SIMPL", "6.6.6, values not in v9.10"),
    U("tWL (SCK low)", 10, None, "ns", "SD-SIMPL", "6.6.6, values not in v9.10"),
    U("tISU (MOSI set-up)", 5, None, "ns", "SD-SIMPL", "6.6.6, values not in v9.10"),
    U("tIH (MOSI hold)", 5, None, "ns", "SD-SIMPL", "6.6.6, values not in v9.10"),
], control=(None, {"tIH (MOSI hold)"}),
    notes="Section 7.8 of the v9.10 Simplified Specification says SPI-mode bus timing is "
          "identical to SD mode, and section 6.6.6, which holds those values, is blank in the "
          "simplified edition. The numbers here are unverified. sd_cmd's header gives no CLKDIV; "
          "the scenario's CLKDIV 1 is used (SCK 5 MHz).")
def sd_run(clock):
    from . import scenarios as sc
    s = sa.record(sc.sd_cmd, clock)
    ns = 1e9 / clock
    per, hi, lo = bursts(s, sc.SCK, 16)
    st, hd = setup_hold_any(s, sc.SCK, sc.MOSI)
    return "CLKDIV 1 (5 ticks a bit: SCK = clock / 10); CMD0 and CMD8", {
        "fPP (SCK)": [clock / p / 1e6 for p in per], "tWH (SCK high)": [x * ns for x in hi],
        "tWL (SCK low)": [x * ns for x in lo], "tISU (MOSI set-up)": [x * ns for x in st],
        "tIH (MOSI hold)": [x * ns for x in hd]}


# =====================================================================================
# SPI device (spi_device): MISO against the mode 0 sampling edge
# =====================================================================================

@judge("spi_device", "mode 0, controller SCK = clock / 32", "SPI device (peripheral), mode 0", "AVR319", [
    JLimit("MISO set-up to SCK rise", 1e-3, None, "ns", "AVR319",
           "section 3: data shifted out and latched in on opposite SCK edges (mode 0: latched on the rise)",
           "> 0"),
    JLimit("MISO hold after SCK rise", 1e-3, None, "ns", "AVR319",
           "section 3: data shifted out and latched in on opposite SCK edges", "> 0"),
], control=(None, {"MISO hold after SCK rise"}),
    notes="SPI has no timing standard, and the numbers a controller needs belong to that "
          "controller. As for JTAG in spec-audit.md, the check is the edge rule only: MISO never "
          "changes on the rising edge the controller samples. Scenario: "
          "pemu.scenarios_ext.spi_device (CLKDIV 0; the controller model's SCK half period is "
          "16 clocks).")
def spi_device_run(clock):
    from . import scenarios_ext as ext
    s = sa.record(ext.spi_device, clock)
    sck = UI(ext.SPID_MOSI - 8 + 1)
    miso = ext.SPID_MISO
    st, hd = setup_hold_any(s, sck, miso, OE(miso))
    ns = 1e9 / clock
    return "CLKDIV 0; two transfers (4 and 2 bytes)", {
        "MISO set-up to SCK rise": [x * ns for x in st], "MISO hold after SCK rise": [x * ns for x in hd]}


# =====================================================================================
# CAN receivers (can_rx, can_rx_line): the ACK bit
# =====================================================================================

# CAN 2.0 Part B section 8: SYNC_SEG 1 TQ, PROP_SEG 1-8, PHASE_SEG1 1-8, PHASE_SEG2 =
# max(PHASE_SEG1, IPT) with IPT <= 2 TQ, 8-25 TQ a bit. Over every legal setting the
# sample point lies between 10/18 (PROP 1, PS1 = PS2 = 8) and 10/11 (PROP 8, PS1 = PS2 = 1)
# of the bit. A transmitter reads the ACK slot at its sample point and the ACK delimiter
# at the next one, so a receiver's ACK must be dominant over [10/18, 10/11] of the slot
# and released before 10/18 of the delimiter, and must not start before 10/11 of the
# CRC delimiter has passed.
SP_EARLY, SP_LATE = 10 / 18, 10 / 11


def _can_ack_limits():
    w = "Part B, 3.2.1 ACK field and 8 Bit Timing (segment lengths)"
    return [
        JLimit("ACK start (bits after slot start)", SP_LATE - 1, SP_EARLY, "bits", "CAN20", w,
               "dominant before the earliest legal sample point; not before the CRC delimiter's latest"),
        JLimit("ACK end (bits after slot start)", SP_LATE, 1 + SP_EARLY, "bits", "CAN20", w,
               "held past the latest sample point; released before the delimiter's earliest"),
        JLimit("frames acknowledged", 1, None, "count", "CAN20", "Part B, 3.2.1 ACK field"),
    ]


def can_ack_measure(s, txd, bus, bit, clock):
    """Per chip ACK pulse on TXD: its start and end in bits from the start of the
    transmitter's ACK slot, found by destuffing the bus from SOF."""
    bus_r = runs(s, bus)
    sofs = [st for k, (lv, st, n) in enumerate(bus_r) if lv == 0 and k > 0
            and bus_r[k - 1][0] == 1 and (bus_r[k - 1][2] >= 10 * bit or k == 1)]
    acks = [(st, n) for lv, st, n in runs(s, txd) if lv == 0 and n < 3 * bit]
    starts, ends = [], []
    for a, n in acks:
        sof = max((x for x in sofs if x < a), default=None)
        if sof is None:
            continue
        lv = lambda k: (s[min(len(s) - 1, sof + int((k + 0.5) * bit))] >> bus) & 1
        real, k, run_v, run_n, need, bits = 0, 0, None, 0, 10 ** 9, []
        while real < need:
            v = lv(k)
            if run_n == 5:                       # a stuff bit
                run_v, run_n = v, 1
            else:
                run_n = run_n + 1 if v == run_v else 1
                run_v = v
                bits.append(v)
                real += 1
                if real == 19:
                    dlc = int("".join(map(str, bits[15:19])), 2)
                    need = 19 + 8 * min(dlc, 8) + 15
            k += 1
        if run_n == 5:                           # a stuff bit after the last CRC bit
            k += 1
        slot = sof + (k + 1) * bit               # k bits through the CRC, then the delimiter
        starts.append((a - slot) / bit)
        ends.append((a + n - slot) / bit)
    return {"ACK start (bits after slot start)": starts, "ACK end (bits after slot start)": ends,
            "frames acknowledged": [len(starts)]}


_CAN_NOTES = ("The sample-point window comes from Part B section 8's segment rules (worked out in "
              "this module's source). The bus is the transmitter model's NRZ grid as the chip's "
              "input sees it, so the offsets carry up to 2 clocks (0.04 bit) of model latency. "
              "The receiver's own sample point is inside the chip and not judged.")


@judge("can_rx", "1 Mbit/s", "CAN 2.0 receiver (the ACK it drives)", "CAN20", _can_ack_limits(),
       control=(None, {"ACK end (bits after slot start)"}), notes=_CAN_NOTES)
def can_rx_run(clock):
    from . import scenarios_ext as ext
    s = sa.record(ext.can_rx, clock)
    m = can_ack_measure(s, ext.CAN_TXD, UI(ext.CAN_RXD - 8), ext.CAN_RX_BIT, clock)
    return "CLKDIV 0 (50 ticks a bit); 6 standard frames", m


@judge("can_rx_line", "1 Mbit/s", "CAN 2.0 receiver (the ACK it drives)", "CAN20", _can_ack_limits(),
       control=(None, {"ACK end (bits after slot start)"}), notes=_CAN_NOTES)
def can_rx_line_run(clock):
    from . import scenarios_ext as ext
    from . import scenarios_v5 as v5
    s = sa.record(v5.can_rx_line, clock)
    m = can_ack_measure(s, v5.CAN_TXD, UI(v5.CAN_RXD - 8), 50, clock)
    return "CLKDIV 0, BITINC 1311 (50 clocks a bit); 5 standard frames", m


# =====================================================================================
# DHT22 / AM2302 (dht22): the host start signal
# =====================================================================================

@judge("dht22", "1 us ticks (CLKDIV 49)", "DHT22 / AM2302 host", "AM2302", [
    JLimit("host start low", 1, None, "ms", "AM2302",
           "section 5, 'Step 1' ('pull low data-bus ... at least 1~10ms')",
           "how long the chip holds the line low to start a reading"),
    JLimit("readings decoded", 2, 2, "count", "AM2302", "section 5 (40-bit response)"),
], control=(p_scale(0.5), {"host start low"}),
    notes="The datasheet's wording ('at least 1~10ms') is read as a minimum of 1 ms; the upper "
          "figure is not a stated maximum. The 20-40 us before the sensor answers is the sensor's, "
          "not the host's. The sensor model answers with the datasheet's nominal pulses.")
def dht22_run(clock):
    from . import scenarios_ext as ext
    us = round(clock / 1e6)

    async def scen(b):
        await ext.dht22(b, us=us)
    s = sa.record(scen, clock)
    lows = [n for lv, st, n in runs(s, OE(ext.DHT_PIN)) if lv == 1]
    return f"CLKDIV {us - 1} (1 us ticks); two readings", {
        "host start low": [n / clock * 1e3 for n in lows], "readings decoded": [len(lows)]}


# =====================================================================================
# IrDA SIR (irda_tx, irda_tx_min)
# =====================================================================================

def _irda_limits(baud):
    nom = 3 / 16 / baud * 1e6
    mx = {2400: 88.55, 9600: 22.13, 19200: 11.07, 38400: 5.96, 57600: 4.34, 115200: 2.23}[baud]
    w = "Table 2 (signaling rate and pulse duration)"
    return [JLimit("signaling rate error", -0.87, 0.87, "%", "VISHAY-IRDA", w),
            JLimit("pulse duration", 1.41, mx, "us", "VISHAY-IRDA", w + f", nominal {nom:.2f} us"),
            JLimit("bytes sent", 8, 8, "count", "VISHAY-IRDA", "Figure 'IR Frame' (start bit, 8 data, stop)")]


def irda_run(clock, baud, prog):
    from .more import irda as mi
    shipped = {115200: mi.CLKDIV_115200, 9600: mi.CLKDIV_9600}   # the header's table at 50 MHz
    div = shipped[baud] if clock == 50e6 else div_rate(clock, 16, baud)
    data = [0x00, 0xFF, 0x55, 0xAA, 0x0F, 0xF0, 0x01, 0x80]

    async def scen(b):
        kw = dict(clkdiv=div, out_base=mi.LED, set_base=mi.LED, set_count=1, out_right=True)
        if prog == "irda_tx_min":
            kw["pull_thresh"] = 9
        await b.setup(0, program(prog), 0, EngineConfig(**kw))
        await b.ram_write(0, data)
        await b.dma(0, 0, len(data))
        await b.start(1)
        await b.run((len(data) * 10 + 4) * 16 * (div + 1))
    s = sa.record(scen, clock)
    bit = 16 * (div + 1)
    flashes = [(st, n) for lv, st, n in runs(s, mi.LED) if lv == 1]
    rate = []
    for (a, _), (c, _) in zip(flashes, flashes[1:]):
        k = round((c - a) / bit)
        if 1 <= k <= 9:
            rate.append((clock * k / (c - a) - baud) / baud * 100)
    starts, t = [], -10 ** 9
    for a, _ in flashes:                     # a start bit: the first flash 9.5 bits after the last start
        if a - t > 9.5 * bit:
            starts.append(a)
            t = a
    return (f"CLKDIV {div} ({bit} clocks a bit, {clock / bit:.0f} baud); 8 bytes by DMA",
            {"signaling rate error": rate, "pulse duration": [n / clock * 1e6 for _, n in flashes],
             "bytes sent": [len(starts)]})


for _p in ("irda_tx", "irda_tx_min"):
    for _b in (115200, 9600):
        JUDGES.append(Judge(_p, f"{_b} baud", "IrDA SIR transmitter", "VISHAY-IRDA", _irda_limits(_b),
                            lambda clock, b=_b, p=_p: irda_run(clock, b, p),
                            (p_scale(1.02), {"signaling rate error"}),
                            notes="CLKDIV is the header's value for 50 MHz (26 for 115200 baud, 324 for 9600). "
                                  "The rate is measured flash to flash."))


# =====================================================================================
# PDM microphone clock (pdm_mic), MP34DT01-M
# =====================================================================================

@judge("pdm_mic", "2.5 MHz clock (CLKDIV 0)", "PDM microphone clock", "MP34DT01", [
    JLimit("fCLK", 1, 3.25, "MHz", "MP34DT01", "Table 5 Timing characteristics (normal mode)"),
    JLimit("clock duty cycle", 40, 60, "%", "MP34DT01", "Table 3, note 3 (duty cycle 40-60%)"),
], control=(p_scale(0.5), {"fCLK"}),
    notes="The header names MP34DT0x-class parts. The data-valid time is the microphone's (and "
          "inside the chip's sampling), so only the clock the chip drives is judged. Scenario: "
          "pemu.more.pdm.pdm_sine.")
def pdm_run(clock):
    from .more import pdm as mp
    s = sa.record(mp.pdm_sine, clock)
    per, hi, lo = bursts(s, mp.CLK_PIN, 100)
    r = inner_runs(s, mp.CLK_PIN)
    duty = [h / (h + l) * 100 for (lh, _, h), (ll, _, l) in zip(r, r[1:]) if lh == 1 and h < 100 and l < 100]
    return "CLKDIV 0 (20 clocks a period)", {"fCLK": [clock / p / 1e6 for p in per],
                                             "clock duty cycle": duty}


# =====================================================================================
# 10BASE-T link pulses (eth_tx, eth_tx_fcs)
# =====================================================================================

def _eth_limits():
    return [JLimit("link test pulse interval", 8, 24, "ms", "UNH-MAU",
                   "Test 14.1.1 (IEEE 802.3 14.2.1.1: 16 ms +-8 ms)"),
            JLimit("TP_IDL to first link test pulse", 8, 24, "ms", "UNH-MAU",
                   "Test 14.1.1 (IEEE 802.3 14.2.1.1: 16 ms +-8 ms)"),
            JLimit("frames sent", 1, None, "count", "UNH-MAU", "-")]


def eth_link_run(clock, fcs):
    from . import eth
    from . import scenarios as sc
    from . import scenarios_v5 as v5

    async def scen(b):
        cfg = v5.eth_tx_fcs_cfg() if fcs else sc.eth_tx_cfg()
        await b.setup(0, program("eth_tx_fcs" if fcs else "eth_tx"), 0, cfg)
        await b.start(1)
        await b.run(int(17e-3 * clock))
        if fcs:
            await v5.eth_send_fcs(b, eth.udp_frame(b"FCS made on chip"))
        else:
            await sc.eth_send(b, sc.eth_hello(1))
        await b.run(int(40e-3 * clock))
    s = sa.record(scen, clock)
    p, n = sc.ETH_TD, sc.ETH_TD + 1
    act = [((v >> p) ^ (v >> n)) & 1 for v in s]
    bursts_, start = [], None
    for i, x in enumerate(act):
        if x and start is None:
            start = i
        elif not x and start is not None and (i - start) * 1e9 / clock < 300 or (
                not x and start is not None and all(not y for y in act[i:i + 20])):
            bursts_.append((start, i))
            start = None
    nlp = [(a, b) for a, b in bursts_ if (b - a) / clock < 300e-9]
    frames = [(a, b) for a, b in bursts_ if (b - a) / clock >= 300e-9]
    ms = 1e3 / clock
    out = {"link test pulse interval": [], "TP_IDL to first link test pulse": [],
           "frames sent": [len(frames)]}
    for (a1, _), (a2, _) in zip(nlp, nlp[1:]):
        if not any(a1 < fa < a2 for fa, _ in frames):
            out["link test pulse interval"].append((a2 - a1) * ms)
    for fa, fb in frames:
        nxt = [a for a, _ in nlp if a > fb]
        if nxt:
            out["TP_IDL to first link test pulse"].append((nxt[0] - fb) * ms)
    return "CLKDIV 0, shipped link pulse settings; one UDP frame", out


for _p, _f in (("eth_tx", False), ("eth_tx_fcs", True)):
    JUDGES.append(Judge(_p, "10 Mbit/s", "10BASE-T transmitter", "UNH-MAU", _eth_limits(),
                        lambda clock, f=_f: eth_link_run(clock, f), (p_scale(0.4), {"link test pulse interval"}),
                        notes="IEEE 802.3 is not public; the UNH-IOL suite restates the link pulse timing. "
                              "The bit rate (10 Mb/s +-0.01%) and the TP_IDL and pulse templates are "
                              "not judged (see spec-audit.md, unsourced). Measured on a full-clock trace."))


# =====================================================================================
# USB low-speed HID keyboard (usb_ls_hid): as usb_ls_dev
# =====================================================================================

def usb_hid_run(clock):
    from . import usbdev, usbhid
    s = sa.record(usbhid.usb_hid_keyboard, clock)
    dp, dm = usbdev.DP, usbdev.DM
    chip = lambda i: (s[i] >> OE(dp)) & 1
    seq, rates, eops = sa.usb_line(s, dp, dm, 33, clock, chip_only=chip)
    delays = []
    for k in range(1, len(seq) - 1):
        x, a, n = seq[k]
        if x == "J" and seq[k - 1][0] == "SE0" and not chip(seq[k - 1][1]) \
                and seq[k + 1][0] == "K" and chip(seq[k + 1][1]):
            delays.append(n / 33)
    return "CLKDIV 0 (33 clocks a bit); enumeration and key reports (pemu.usbhid)", \
        {"data rate": rates, "EOP SE0": eops, "response inter-packet delay": delays}


def _usb_dev_limits():
    case = next(c for c in sa.PROTOCOLS["usb"]["cases"] if c.program == "usb_ls_dev")
    return list(case.limits)


JUDGES.append(Judge("usb_ls_hid", "enumeration and reports", "USB low-speed device", "USB20",
                    _usb_dev_limits(), usb_hid_run, (p_scale(1.03), {"data rate"}),
                    notes="The same limits as usb_ls_dev (spec-audit.md)."))


# =====================================================================================
# VGA 640 x 480 at 60 Hz (vga_sync and the picture programs), VESA DMT
# =====================================================================================

DMT_PCLK = 25.175
DMT = dict(h_total=800, h_sync=96, h_back=48, h_active=640, h_front=16,
           v_total=525, v_sync=2, v_back=33, v_active=480, v_front=10)


def _vga_sync_limits():
    w = "640 x 480 at 60 Hz, Detailed Timing Parameters"
    return [
        JLimit("pixel clock", DMT_PCLK * 0.995, DMT_PCLK * 1.005, "MHz", "DMT", w + " (25.175 MHz +-0.5%)",
               "line period / 800 pixels"),
        JLimit("H total", 800, 800, "pixels", "DMT", w + " (Hor Total 800)"),
        JLimit("H sync (low)", 96, 96, "pixels", "DMT", w + " (Hor Sync Time 96, NEGATIVE)"),
        JLimit("V total", 525, 525, "lines", "DMT", w + " (Ver Total 525)"),
        JLimit("V sync (low)", 2, 2, "lines", "DMT", w + " (Ver Sync Time 2, NEGATIVE)"),
        JLimit("V sync start after last addressable line", 10, 10, "lines", "DMT",
               w + " (Ver Sync Start 490: bottom border 8 + front porch 2)"),
        JLimit("colour outside addressable area + borders", 0, 0, "samples", "DMT",
               w + " (Hor Blank 648-792, Ver Blank 488-517)",
               "a colour wire high during horizontal or vertical blanking"),
    ]


def vga_measure(s, clock):
    from . import vga
    # skip the start-up (the wires are low until vga_sync first writes them): begin 40 lines
    # before the first VSYNC fall that follows a long high, so the window holds two falls
    vr = runs([v & 0xFF for v in s], vga.VSYNC)
    first = next((st for k, (lv, st, n) in enumerate(vr)
                  if lv == 0 and k > 0 and vr[k - 1][2] > 100 * vga.LINE_CLOCKS), 0)
    s = s[max(0, first - 40 * vga.LINE_CLOCKS):]
    hs = [(v >> vga.HSYNC) & 1 for v in s]
    vs_ = [(v >> vga.VSYNC) & 1 for v in s]
    falls = [i for i in range(1, len(s)) if hs[i - 1] and not hs[i]]
    per = [b - a for a, b in zip(falls, falls[1:])]
    line = sorted(per)[len(per) // 2] if per else 1
    px = line / 800                              # clocks a pixel, from the measured line
    low = [n for lv, st, n in inner_runs([v & 0xFF for v in s], vga.HSYNC) if lv == 0]
    vlows = [(st, n) for lv, st, n in inner_runs([v & 0xFF for v in s], vga.VSYNC) if lv == 0]
    vfalls = [st for st, n in vlows]
    out = {"pixel clock": [clock / (p / 800) / 1e6 for p in per],
           "H total": [p / px for p in per], "H sync (low)": [n / px for n in low],
           "V total": [(b - a) / line for a, b in zip(vfalls, vfalls[1:])],
           "V sync (low)": [n / line for st, n in vlows]}
    # addressable lines: those with any colour inside the line (vga_sync gives every
    # visible line a background); blanking per DMT relative to each HSYNC fall
    colour = 0x77
    blank_h = (-8 * px, (96 + 40) * px)          # 648..792 of 800, from the sync start at 656
    bad = 0
    lines_with_colour = []
    for k, f in enumerate(falls[:-1]):
        seg = range(f, falls[k + 1])
        c = [i for i in seg if s[i] & colour]
        lines_with_colour.append(bool(c))
        for i in c:
            d = i - f
            if blank_h[0] <= d < blank_h[1] or d >= falls[k + 1] - f + blank_h[0]:
                bad += 1
    # vertical: the vsync fall is 10 lines after the last addressable line
    vstart = []
    for vf in vfalls:
        k = max((j for j, f in enumerate(falls[:-1]) if f < vf), default=None)
        if k is None:
            continue
        last = max((j for j in range(k + 1) if lines_with_colour[j]), default=None)
        if last is not None:
            vstart.append(round((vf - falls[last]) / line) - 1 + 0)
        # colour in vertical blanking (lines between the vsync and the next addressable line)
    out["V sync start after last addressable line"] = vstart
    vb = 0
    for vf, n in vlows:
        for j, f in enumerate(falls[:-1]):
            if vf - 8 * line <= f < vf + (2 + 25) * line and lines_with_colour[j]:
                vb += 1
    out["colour outside addressable area + borders"] = [bad + vb]
    return out


def vga_design_run(clock, design, frames=2.0):
    import os
    from . import video
    SW = os.path.join(os.path.dirname(__file__), "..")

    async def scen(b):
        d = video.Design.load(os.path.join(SW, "designs", design + ".json"))
        await d.setup(b)
        await b.run(int(frames * 840_000))
    s = sa.record(scen, clock)
    return s


_VGA = {}


def vga_run(clock, design):
    if sa.Rec is _PRec:                          # a control: always a fresh, perturbed run
        s = vga_design_run(clock, design)
    else:
        if (design, clock) not in _VGA:          # vga_scene and vga_car share one design
            _VGA[(design, clock)] = vga_design_run(clock, design)
        s = _VGA[(design, clock)]
    return f"CLKDIV 15 (vga_sync), designs/{design}.json; two frames, judged from the first VSYNC", vga_measure(s, clock)


_VGA_NOTES = ("DMT lists 640 x 480 at 60 Hz as an industry timing with a 25.175 MHz +-0.5% pixel "
              "clock. The chip makes it from 50 MHz with 2 clocks a pixel: 25.000 MHz. Sync widths, "
              "totals and porches are judged in pixels and lines of the measured clock. A picture "
              "program is judged on the frame it shares with vga_sync: the syncs must stay intact and "
              "its colour must stay out of the blanking intervals. The pixel clock belongs to "
              "vga_sync and is judged there only.")
JUDGES.append(Judge("vga_sync", "640 x 480, sunset picture", "VGA 640 x 480 at 60 Hz", "DMT",
                    _vga_sync_limits(), lambda clock: vga_run(clock, "sunset"),
                    (p_move(3, False, 1600, "every VSYNC fall delayed 1 line (a 1-line pulse)"), {"V sync (low)"}),
                    notes=_VGA_NOTES))
for _p, _d in (("vga_pixels", "sunset"), ("vga_plasma", "plasma"), ("vga_scene", "synthwave"),
               ("vga_car", "synthwave")):
    JUDGES.append(Judge(_p, f"designs/{_d}.json", "VGA 640 x 480 at 60 Hz (picture engine)", "DMT",
                        [l for l in _vga_sync_limits() if l.param != "pixel clock"],
                        lambda clock, d=_d: vga_run(clock, d),
                        (p_force(0, 1, 0.5, 840_000 // 20, "R1 forced on for 1/20 frame"),
                         {"colour outside addressable area + borders"}), notes=_VGA_NOTES))


# ----- controls that need program-specific pins ------------------------------------

def _late_controls():
    from . import scenarios as sc
    from . import scenarios_ext as ext
    from .more import limits as ml
    from .more import mdio as mm
    fix = {
        "mdio": p_align(mm.MDIO, mm.MDC),
        "qspi_read": p_align(ml.IO[0], ml.SCK),
        "sd_cmd": p_align(sc.MOSI, sc.SCK),
        "spi_device": p_align(ext.SPID_MISO, UI(ext.SPID_MOSI - 8 + 1)),
        "can_rx": p_move(ext.CAN_TXD, True, 35, "the end of every ACK pulse delayed 0.7 bit"),
        "can_rx_line": p_move(12, True, 35, "the end of every ACK pulse delayed 0.7 bit"),
    }
    for j in JUDGES:
        if j.program in fix and j.control and j.control[0] is None:
            j.control = (fix[j.program], j.control[1])


_late_controls()


# =====================================================================================
# running
# =====================================================================================

def run_judge(j, clock=CLOCK):
    cfg, m = j.run(clock)
    rows = []
    for lim in j.limits:
        r = Row(j.program, clock, j.program, cfg, lim, list(m.get(lim.param, []))).judge()
        r.setting = j.setting
        rows.append(r)
    return cfg, rows


def run_control(j, clock=CLOCK):
    """The judge on a perturbed trace: (ok, text). ok when every expected
    parameter fails (and at least one is expected)."""
    if not j.control or not j.control[1]:
        return None, "no control"
    fn, want = j.control
    cfg, m = run_perturbed(j, clock, fn)
    failed = set()
    for lim in j.limits:
        r = Row(j.program, clock, j.program, cfg, lim, list(m.get(lim.param, []))).judge()
        if r.ok is False:
            failed.add(lim.param)
    ok = want <= failed
    return ok, f"{fn.text}: fails {', '.join(sorted(failed)) or 'nothing'}"


def verdict(rows_by_judge):
    """Per program: 'within', 'OUT' or 'unmeasured', from shipped judges' verified rows."""
    out = {}
    for j, cfg, rows in rows_by_judge:
        if not j.shipped:
            continue
        v = out.setdefault(j.program, {"rows": [], "out": [], "none": []})
        for r in rows:
            if not verified(r.limit):
                continue
            v["rows"].append(r)
            if r.ok is False:
                v["out"].append((j, r))
            elif r.ok is None:
                v["none"].append((j, r))
    return out


# ----- clock-ratio sweep -----------------------------------------------------------

SWEEP_CLOCKS = (50e6, 66e6)


def sweep():
    """Rate error of every CLKDIV the header formula picks, per standard rate.
    Analytic from the program's ticks per bit, which the judges measure at
    the shipped settings."""
    rows = []
    spec = [
        ("uart_tx, uart_tx_min", 8, [1200, 2400, 4800, 9600, 19200, 38400, 57600, 115200, 230400,
                                     460800, 921600, 1000000], 1.0, "MODBUS 3.2 (+-1%)"),
        ("irda_tx, irda_tx_min", 16, [2400, 9600, 19200, 38400, 57600, 115200], 0.87,
         "IrDA SIR (Vishay 82513 Table 2, +-0.87%)"),
        ("can_tx", 25, [10e3, 20e3, 50e3, 125e3, 250e3, 500e3, 1e6], 1.58, "CAN 2.0 Part B 9 (1.58%)"),
        ("can_rx", 50, [10e3, 20e3, 50e3, 125e3, 250e3, 500e3, 1e6], 1.58, "CAN 2.0 Part B 9 (1.58%)"),
        ("lin", 16, [2400, 9600, 10417, 19200], 1.5, "LIN 2.2A Table 6.1 (FTOL_RES_SLAVE 1.5%)"),
        ("dali", 32, [1200], 10.0, "AN1465 (1200 bit/s +-10%)"),
    ]
    for progs, ticks, rates, tol, src in spec:
        for clk in SWEEP_CLOCKS:
            for rate in rates:
                div = div_rate(clk, ticks, rate)
                actual = clk / (ticks * (div + 1))
                err = (actual - rate) / rate * 100
                rows.append(dict(programs=progs, clock=clk, rate=rate, ticks=ticks, clkdiv=div,
                                 actual=actual, err=err, tol=tol, ok=abs(err) <= tol, src=src))
    return rows


def i2c_sweep():
    """fSCL and tLOW for i2c_master (10 ticks a bit, SCL low 5 ticks: measured
    by the audit judges) at the CLKDIV the header rule gives."""
    rows = []
    for clk in SWEEP_CLOCKS:
        for mode, fmax, tlow in (("Standard-mode", 100e3, 4.7), ("Fast-mode", 400e3, 1.3)):
            div = sa.div_max(clk, 10, fmax)
            f = clk / (10 * (div + 1))
            tl = 5 * (div + 1) / clk * 1e6
            rows.append(dict(mode=mode, clock=clk, clkdiv=div, f=f, tlow=tl, tlow_min=tlow,
                             ok=f <= fmax and tl >= tlow - 1e-9))
    return rows


# ----- report ----------------------------------------------------------------------

def run_all(only=None, controls=True, log=print):
    results = []
    for j in JUDGES:
        if only and j.program not in only:
            continue
        cfg, rows = run_judge(j)
        ctl = run_control(j) if controls else (None, "not run")
        results.append((j, cfg, rows, ctl))
        if log:
            bad = [r for r in rows if r.ok is False and verified(r.limit)]
            log(f"{j.program:14s} {j.setting:34s} {len(rows) - len(bad)}/{len(rows)} within"
                + (f" -- OUT: {', '.join(r.limit.param for r in bad)}" if bad else "")
                + (f"   control: {'FAILS as it must' if ctl[0] else 'DID NOT FAIL' if ctl[0] is False else ctl[1]}"
                   if controls else ""))
    return results


def counts(results, only=None):
    v = verdict([(j, cfg, rows) for j, cfg, rows, _ in results])
    progs = [p for p in PIN_PROGRAMS if not only or p in only]
    within = [p for p in progs if p in v and not v[p]["out"] and p not in NA]
    out = [p for p in progs if p in v and v[p]["out"] and p not in NA]
    na = [p for p in progs if p in NA]
    missing = [p for p in progs if p not in v and p not in NA]
    return within, out, na, missing, v


def fmt(x, unit):
    return sa.fmt(x, unit)


def summary_line(within, out, na):
    return (f"{len(within)} of {len(PIN_PROGRAMS)} pin-driving programs meet every checked limit in "
            f"every configuration we document or test (50 MHz); {len(out)} {'violates' if len(out) == 1 else 'violate'} at least one "
            f"({', '.join(out) if out else 'none'}); {len(na)} have no public timing specification "
            f"we could verify.")


FINDINGS = {
    ("vga_sync", "pixel clock"): (
        "The chip makes a 25.000 MHz pixel (2 clocks of 50 MHz). DMT asks for 25.175 MHz +-0.5%, "
        "so the clock is 0.70% low against a 0.50% tolerance. Every sync width, porch and total is "
        "exact in pixels and lines, so the line rate (31.25 kHz) and frame rate (59.52 Hz) are 0.70% "
        "low too. vga_sync's header says monitors accept this mode, and the scenarios decode it, "
        "but the DMT tolerance is not met. No CLKDIV fixes it: the pixel is a whole number of chip "
        "clocks, so at 2 clocks a pixel it needs a chip clock of 50.10 to 50.60 MHz."),
    ("uart_tx", "stop bits (no parity)"): (
        "uart_tx makes 8N1 characters. A Modbus RTU frame sent by DMA without host pacing has 1 stop "
        "bit where Modbus asks for 2 without parity. The host-paced Modbus case (the stacked check) "
        "passes. The proposed uart_tx_8n2 in spec-audit.md fixes the DMA case. A program counts "
        "as within only if every configuration we document or test for it is, so uart_tx counts "
        "as violating."),
}


def write_doc(results, path):
    within, out, na, missing, v = counts(results)
    L = []
    w = L.append
    w("# Spec judges: every pin-driving program against its protocol's timing limits\n")
    w("Generated by `python3 -m pemu.spec_judges --doc ../docs/spec-judges.md` (run in `sw/`) from "
      "[`sw/pemu/spec_judges.py`](../sw/pemu/spec_judges.py). Do not edit by hand.\n")
    w("sigrok's decoders are lenient, so a decoded frame is not a conformant one. This page "
      "judges each of the 48 shipped programs that drive pins against the timing limits its "
      "protocol publishes. Each program runs on the cycle-exact Python model at 50 MHz, in every "
      "configuration we document or test for it. A program counts as within only if all of them "
      "are. The tool measures every limited parameter from the pin trace, as min "
      "and max over a scenario. Each limit names its document and section. Most judges come from "
      "the [spec audit](spec-audit.md). This page adds the programs the audit did not cover.\n")
    w(f"**Summary: {summary_line(within, out, na)}**\n")
    if missing:
        w(f"Not run in this report: {', '.join(missing)}.\n")
    w("## Per program\n")
    w("| Program | Verdict | Judged settings | Checked limits | Worst margin or violation | Sources |")
    w("|---|---|---|---|---|---|")
    for p in PIN_PROGRAMS:
        if p in NA and p not in v:
            w(f"| `{p}` | N/A | - | - | {NA[p]} | - |")
            continue
        if p not in v:
            w(f"| `{p}` | not run | - | - | - | - |")
            continue
        rs = v[p]["rows"]
        js = [j for j, cfg, rows, _ in results if j.program == p and j.shipped]
        settings = "; ".join(sorted({j.setting for j in js}))
        srcs = ", ".join(sorted({r.limit.doc for r in rs} | {l.doc for j in js for l in j.limits}))
        if p in NA:
            verdict_txt = "N/A (unverified limits only)"
        elif v[p]["out"]:
            verdict_txt = "**OUT**"
        else:
            verdict_txt = "within"
        if v[p]["out"]:
            worst = "; ".join(f"{r.limit.param} {fmt(r.worst, r.limit.unit)} vs {sa.limit_text(r.limit)} "
                              f"(by {fmt(-r.margin, r.limit.unit)} {r.limit.unit})" for j, r in v[p]["out"])
        else:
            m = [r for r in rs if r.ok and r.margin is not None
                 and not (r.limit.unit == "count" and r.limit.lo == r.limit.hi)]
            if m:
                r = min(m, key=lambda r: r.margin / (abs(r.limit.lo or r.limit.hi or 1) or 1))
                worst = f"{r.limit.param}: {fmt(r.worst, r.limit.unit)} {r.limit.unit}, margin {fmt(r.margin, r.limit.unit)}"
            else:
                worst = "-"
        if v[p]["none"]:
            worst += f" (not measured: {', '.join(sorted({r.limit.param for _, r in v[p]['none']}))})"
        n = len(rs)
        w(f"| `{p}` | {verdict_txt} | {settings} | {n} | {worst} | {srcs} |")
    w("")
    w("## Violations\n")
    viol = [(j, r) for j, cfg, rows, _ in results for r in rows if r.ok is False and verified(r.limit)]
    if not viol:
        w("None.\n")
    else:
        w("| Program | Setting | Parameter | Limit | Measured worst | Exceeds by | Source |")
        w("|---|---|---|---|---|---|---|")
        for j, r in viol:
            w(f"| `{j.program}` | {j.setting} | {r.limit.param} | {sa.limit_text(r.limit)} | "
              f"{fmt(r.worst, r.limit.unit)} | {fmt(-r.margin, r.limit.unit)} {r.limit.unit} | "
              f"{r.limit.doc}, {r.limit.where} |")
        w("")
    seen = set()
    for j, r in viol:
        k = (j.program, r.limit.param)
        if k in FINDINGS and k not in seen:
            seen.add(k)
            w(f"- **`{j.program}`, {r.limit.param}**: {FINDINGS[k]}")
    w("")
    unv = [(j, r) for j, cfg, rows, _ in results for r in rows if not verified(r.limit)]
    w("## Unverified limits (measured, not counted)\n")
    w("| Program | Parameter | Limit | Measured worst | Within | Why unverified |")
    w("|---|---|---|---|---|---|")
    for j, r in unv:
        w(f"| `{j.program}` | {r.limit.param} | {sa.limit_text(r.limit)} | {fmt(r.worst, r.limit.unit)} | "
          f"{'yes' if r.ok else 'no' if r.ok is False else '-'} | {r.limit.doc}: see Documents |")
    w("")
    w("## Negative controls\n")
    w("Each judge runs again with every recorded trace perturbed. It must then fail. A control "
      "that does not fail means the judge cannot see the fault it claims to check.\n")
    w("| Program | Setting | Perturbation | Must fail | Result |")
    w("|---|---|---|---|---|")
    for j, cfg, rows, ctl in results:
        if not j.control or not j.control[1]:
            w(f"| `{j.program}` | {j.setting} | - | - | no control |")
            continue
        res = "fails, as it must" if ctl[0] else ("**did not fail**" if ctl[0] is False else ctl[1])
        w(f"| `{j.program}` | {j.setting} | {j.control[0].text} | {', '.join(sorted(j.control[1]))} | "
          f"{res} ({ctl[1].split(': fails ')[-1] if ctl[0] is not None else ''}) |")
    w("")
    w("## Clock-ratio sweep\n")
    w("For a rate set by CLKDIV, the header's formula picks the nearest divider. The table gives "
      "the rate error that leaves at each standard rate, at the shipped 50 MHz and at the 66 MHz "
      "the layout is signed off for. The ticks per bit are the program's, measured by the judges "
      "above at the shipped settings.\n")
    w("| Programs | Clock | Rate | Ticks a bit | CLKDIV | Actual | Error | Limit | Within |")
    w("|---|---|---|---|---|---|---|---|---|")
    for r in sweep():
        w(f"| {r['programs']} | {r['clock'] / 1e6:.0f} MHz | {r['rate']:g} | {r['ticks']} | {r['clkdiv']} | "
          f"{r['actual']:.1f} | {r['err']:+.2f}% | +-{r['tol']:g}% ({r['src']}) | {'yes' if r['ok'] else '**no**'} |")
    w("")
    w("`i2c_master` at the header's CLKDIV rule (a bit is 10 ticks, SCL low 5 ticks):\n")
    w("| Mode | Clock | CLKDIV | fSCL | tLOW | tLOW min (UM10204 Table 11) | Within |")
    w("|---|---|---|---|---|---|---|")
    for r in i2c_sweep():
        w(f"| {r['mode']} | {r['clock'] / 1e6:.0f} MHz | {r['clkdiv']} | {r['f'] / 1e3:.2f} kHz | "
          f"{r['tlow']:.3f} us | {r['tlow_min']} us | {'yes' if r['ok'] else '**no**'} |")
    w("")
    w("## Per judge\n")
    for j, cfg, rows, ctl in results:
        w(f"### `{j.program}`, {j.setting}\n")
        w(f"{j.title}. Specification: {DOCS[j.spec]}. Run: {cfg}."
          + (" From the spec audit." if j.origin == "audit" else "")
          + ("" if j.shipped else " **Not a shipped setting: shown, not counted.**") + "\n")
        if j.notes and j.origin == "new":
            w(j.notes + "\n")
        w("| Parameter | Limit | Min | Max | n | Margin | Result | Source |")
        w("|---|---|---|---|---|---|---|---|")
        for r in rows:
            vals = [x for x in r.values if x is not None]
            lo = fmt(min(vals), r.limit.unit) if vals else "-"
            hi = fmt(max(vals), r.limit.unit) if vals else "-"
            res = "within" if r.ok else ("**OUT**" if r.ok is False else "not measured")
            if not verified(r.limit):
                res += " (unverified)"
            w(f"| {r.limit.param} | {sa.limit_text(r.limit)} | {lo} | {hi} | {r.n} | "
              f"{fmt(r.margin, r.limit.unit)} | {res} | {r.limit.doc}, {r.limit.where} |")
        w("")
    w("## Programs with no public timing specification\n")
    w("| Program | Why |")
    w("|---|---|")
    for p, why in NA.items():
        w(f"| `{p}` | {why} |")
    w("")
    w("## How it measures\n")
    w("The model is sampled once per clock, so every time is a whole number of 20 ns clocks. "
      "The pins are ideal, with zero rise and fall time. A real board's edges come off the "
      "margins shown here. The model is deterministic, so one scenario gives one trace. Min and "
      "max are over every instance of the parameter in that trace. Verdicts use 50 MHz, the "
      "clock the firmware is written for. The 66 MHz results are in the spec audit and the sweep "
      "above.\n")
    w("## Documents\n")
    used = sorted({r.limit.doc for j, cfg, rows, _ in results for r in rows})
    for d in used:
        w(f"- **{d}**: {DOCS[d]}")
    w("")
    with open(path, "w") as f:
        f.write("\n".join(L))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--only", nargs="*", help="program names")
    ap.add_argument("--doc", help="write the markdown report here")
    ap.add_argument("--json", help="write every row as JSON here")
    ap.add_argument("--no-controls", action="store_true")
    a = ap.parse_args(argv)
    results = run_all(a.only, not a.no_controls)
    within, out, na, missing, v = counts(results, a.only)
    print("\n" + summary_line(within, out, na))
    bad_ctl = [(j.program, j.setting) for j, _, _, c in results if c[0] is False]
    if bad_ctl:
        print("controls that did not fail:", bad_ctl)
    if a.doc:
        write_doc(results, a.doc)
    if a.json:
        with open(a.json, "w") as f:
            json.dump([dict(program=j.program, setting=j.setting, shipped=j.shipped, config=cfg,
                            control=c[1], control_ok=c[0],
                            rows=[dict(parameter=r.limit.param, lo=r.limit.lo, hi=r.limit.hi,
                                       unit=r.limit.unit, doc=r.limit.doc, where=r.limit.where,
                                       verified=verified(r.limit), n=r.n, worst=r.worst,
                                       margin=r.margin, ok=r.ok,
                                       min=min(r.values) if r.values else None,
                                       max=max(r.values) if r.values else None) for r in rows])
                       for j, cfg, rows, c in results], f, indent=1)
    return 1 if bad_ctl else 0


if __name__ == "__main__":
    sys.exit(main())
