"""Spec audit: every shipped protocol program against the official limits.

sigrok's decoders are lenient: they decode a byte whose bit is 20% short,
an I2C START held for half the time the bus specification asks, or a
WS2812 bit whose low time a newer LED rejects. This tool takes each
shipped program, runs it on the Python model (sw/pemu/model.py) at the
clock the chip runs at (50 MHz) and at the 66 MHz the layout is signed
off for, measures every limited parameter from the pin edges, and checks
it against a limits table written from the protocol's own specification
or the target part's datasheet. Every limit carries the document and the
section or table it comes from. A limit that could not be read in a
public document is not in the table (see UNSOURCED).

    cd sw
    python3 -m pemu.spec_audit                    # all protocols, both clocks
    python3 -m pemu.spec_audit --only i2c ws2812  # some of them
    python3 -m pemu.spec_audit --doc ../docs/spec-audit.md
    python3 -m pemu.spec_audit --json out.json
    python3 -m pemu.spec_audit --proposed         # also the proposed program fixes

Exit status: 0 when every violation found is one listed in KNOWN (the
findings in docs/spec-audit.md), 1 when a new violation appears or a
known one disappears (then KNOWN and the doc must be updated).

How a parameter is measured. The model is sampled once per clock, so
every time is a whole number of clocks (20 ns at 50 MHz, 15.15 ns at
66 MHz); an edge at sample i means the pin changed between clock i - 1
and clock i. The pins are ideal: zero rise and fall time, no pull-up RC.
Where a specification measures a time between threshold crossings (I2C
uses 30% and 70% of VDD), a real board's rise time comes off the margin
shown here (see the per-protocol notes). Receive-only programs have
nothing to measure on their outputs; for those the tool drives the
input with the specification's extreme timings and checks that the
program still decodes, which is the receiver's side of the same limit.

Where CLKDIV has to be chosen for 66 MHz, the tool uses the program's
own formula (in its header comment): rounded to the nearest integer for
a bit rate (UART, CAN, USB, DALI, LIN), and rounded so the frequency
does not exceed the maximum for a bus with a maximum clock (I2C, SPI).
"""

import argparse
import asyncio
import json
import math
import os
import sys
from dataclasses import dataclass, field

from .asm import assemble, assemble_file
from .bench import ModelBench
from .host import EngineConfig
from .model import A_PIN_CLR, A_PIN_OE, A_PIN_SET

PROGRAMS = os.path.join(os.path.dirname(__file__), "..", "programs")
PROPOSED = os.path.join(PROGRAMS, "proposed")
CLOCKS = (50e6, 66e6)


def program(name, proposed=False):
    return assemble_file(os.path.join(PROPOSED if proposed else PROGRAMS, name + ".pasm"))



# ----- documents -------------------------------------------------------------------

DOCS = {
    "UM10204": "NXP UM10204, I2C-bus specification and user manual, Rev. 7.0, 1 Oct 2021",
    "W25Q128JV": "Winbond W25Q128JV datasheet, revision F, 27 Mar 2018",
    "MODBUS": "Modbus over Serial Line Specification and Implementation Guide V1.02 (modbus.org, 2006)",
    "WS2812B-V5": "Worldsemi WS2812B datasheet Ver. No. V5 (WS2812B-V5, 2019-03-23)",
    "WS2812B": "Worldsemi WS2812B datasheet (earlier issue, 'TH+TL = 1.25 us +-600 ns')",
    "DS18B20": "Maxim DS18B20 datasheet (rev. 042208), AC Electrical Characteristics",
    "CAN20": "Bosch CAN Specification Version 2.0 (1991), Part B",
    "USB20": "Universal Serial Bus Specification Revision 2.0 (27 Apr 2000; usb.org usb_20_20211008.zip)",
    "E1.11": "ANSI E1.11-2008 (R2018), DMX512-A (ESTA)",
    "AN1465": "Microchip AN1465, Digitally Addressable Lighting Interface (DALI) Communication "
              "(quotes IEC 62386-101/102, which is not public)",
    "VISHAY-IR": "Vishay 80071, Data Formats for IR Remote Control (NEC code)",
    "ADIv5": "ARM IHI 0031A, ARM Debug Interface v5 Architecture Specification (2006)",
    "SSYA002": "Texas Instruments SSYA002C, IEEE Std 1149.1 (JTAG) Testability Primer",
    "UNH-MAU": "UNH-IOL Clause 14 10BASE-T MAU Test Suite v5.2 (restates IEEE 802.3 clause 14 "
               "limits with their subclause numbers; IEEE 802.3 itself is not public)",
    "RFC1662": "IETF RFC 1662, PPP in HDLC-like Framing (1994)",
    "LIN2.2A": "LIN Specification Package Revision 2.2A (LIN Consortium, 2010)",
}


# ----- limits ----------------------------------------------------------------------

@dataclass
class Limit:
    param: str
    lo: float | None
    hi: float | None
    unit: str            # "ns", "us", "ms", "kHz", "MHz", "%", "bits", "clocks", "count"
    doc: str             # key of DOCS
    where: str           # section / table / figure in that document
    note: str = ""


UNIT = {"ns": 1e-9, "us": 1e-6, "ms": 1e-3, "s": 1.0, "kHz": 1e3, "MHz": 1e6, "Hz": 1.0,
        "%": 1.0, "bits": 1.0, "count": 1.0, "ppm": 1.0, "TQ": 1.0}


@dataclass
class Row:
    proto: str
    clock: float
    program: str
    config: str
    limit: Limit
    values: list            # measured, in the limit's unit
    worst: float | None = None
    margin: float | None = None
    ok: bool | None = None
    n: int = 0

    def judge(self):
        v = [x for x in self.values if x is not None]
        self.n = len(v)
        if not v:
            self.ok = None
            return self
        lim = self.limit
        margins = []
        for x in v:
            m = []
            if lim.lo is not None:
                m.append(x - lim.lo)
            if lim.hi is not None:
                m.append(lim.hi - x)
            margins.append((min(m), x))
        self.margin, self.worst = min(margins)
        self.ok = self.margin >= -1e-9 * max(1.0, abs(self.worst))
        return self


# ----- traces ----------------------------------------------------------------------

class Rec:
    """Bench monitor: per clock, the wires (bits 0-15), ui_in as driven
    (bits 16-23) and the chip's output enables for uio (bits 24-31)."""

    def __init__(self, bench):
        self.b, self.s = bench, []
        self._same = {}

    def step(self, wires):
        v = wires & 0xFFFF | (self.b.ui_drive & 0xFF) << 16 | (self.b.core.pin_oe & 0xFF) << 24
        self.s.append(self._same.setdefault(v, v))


def UI(k):
    return 16 + k


def OE(k):
    return 24 + k


def edges(samples, bit, start=0, end=None):
    """[(index, new level)] for every change of `bit`."""
    out = []
    end = len(samples) if end is None else end
    prev = (samples[start] >> bit) & 1 if samples else 0
    for i in range(start + 1, end):
        v = (samples[i] >> bit) & 1
        if v != prev:
            out.append((i, v))
            prev = v
    return out


def runs(samples, bit):
    """[(level, start, length)] of every run of `bit`, the first and last
    (cut by the trace ends) included."""
    out, start = [], 0
    if not samples:
        return out
    prev = (samples[0] >> bit) & 1
    for i in range(1, len(samples)):
        v = (samples[i] >> bit) & 1
        if v != prev:
            out.append((prev, start, i - start))
            start, prev = i, v
    out.append((prev, start, len(samples) - start))
    return out


def inner_runs(samples, bit):
    """Runs bounded by edges on both sides."""
    r = runs(samples, bit)
    return r[1:-1]


def record(scenario, clock):
    b = ModelBench()
    rec = b.monitor(Rec(b))
    asyncio.run(scenario(b))
    return rec.s


def div_rate(clock, ticks_per_unit, rate):
    """CLKDIV for an exact rate: nearest integer of clock / (ticks * rate) - 1."""
    return max(0, round(clock / (ticks_per_unit * rate)) - 1)


def div_max(clock, ticks_per_unit, fmax):
    """CLKDIV for a bus with a maximum clock: the smallest that stays at or under it."""
    return max(0, math.ceil(clock / (ticks_per_unit * fmax)) - 1)


# ----- protocol registry -----------------------------------------------------------

@dataclass
class Case:
    """One program in one setting: run(clock) -> (config text, {param: [values]})."""
    proto: str
    program: str
    setting: str
    limits: list
    run: object
    clocks: tuple = CLOCKS
    notes: str = ""
    proposed: bool = False


PROTOCOLS = {}       # proto key -> {"title", "spec", "cases": [Case], "notes"}


def protocol(key, title, spec, notes=""):
    PROTOCOLS[key] = {"title": title, "spec": spec, "cases": [], "notes": notes}


def case(proto, program_name, setting, limits, clocks=CLOCKS, notes="", proposed=False):
    def deco(fn):
        PROTOCOLS[proto]["cases"].append(Case(proto, program_name, setting, limits, fn, clocks,
                                              notes, proposed))
        return fn
    return deco


# =====================================================================================
# I2C (i2c_master)
# =====================================================================================

protocol("i2c", "I2C controller", "UM10204",
         notes="Pins are ideal here: UM10204 measures tHIGH/tLOW and the set-up and hold times "
               "between 30% and 70% of VDD, so on a board the SCL/SDA rise time (up to 1000 ns "
               "in Standard-mode, 300 ns in Fast-mode) is taken out of tHIGH, tSU;STA, tSU;STO "
               "and tSU;DAT and added to tLOW. A zero or negative margin here is a violation "
               "on any board.")


def _i2c_limits(mode):
    sm = mode == "Sm"
    T = "Table 11"
    return [
        Limit("fSCL", 0, 100 if sm else 400, "kHz", "UM10204", T),
        Limit("tHD;STA", 4.0 if sm else 0.6, None, "us", "UM10204", T),
        Limit("tLOW", 4.7 if sm else 1.3, None, "us", "UM10204", T),
        Limit("tHIGH", 4.0 if sm else 0.6, None, "us", "UM10204", T),
        Limit("tSU;STA", 4.7 if sm else 0.6, None, "us", "UM10204", T),
        Limit("tHD;DAT", 0, None, "us", "UM10204", T + " (I2C-bus devices)"),
        Limit("tSU;DAT", 250 if sm else 100, None, "ns", "UM10204", T),
        Limit("tSU;STO", 4.0 if sm else 0.6, None, "us", "UM10204", T),
        Limit("tBUF", 4.7 if sm else 1.3, None, "us", "UM10204", T),
    ]


def i2c_measure(s, sda, scl, clock):
    """Measure UM10204 Table 11 parameters on a trace. SDA set-up/hold
    count only SDA edges the chip makes (its output enable changed)."""
    us = 1e6 / clock
    out = {k: [] for k in ("fSCL", "tHD;STA", "tLOW", "tHIGH", "tSU;STA", "tHD;DAT", "tSU;DAT",
                           "tSU;STO", "tBUF")}
    busy = False
    last_scl_rise = last_scl_fall = None
    last_stop = None
    pending_start = None          # index of a START, waiting for SCL to fall
    sda_edge = None               # last chip-made SDA edge while SCL low
    rises = []
    prev = s[0]
    for i in range(1, len(s)):
        v = s[i]
        if v == prev:
            continue
        d_scl = ((v ^ prev) >> scl) & 1
        d_sda = ((v ^ prev) >> sda) & 1
        scl_now = (v >> scl) & 1
        sda_now = (v >> sda) & 1
        chip_sda = ((v ^ prev) >> OE(sda - 0)) & 1 if sda < 8 else 0
        if d_sda and not d_scl and scl_now:          # SDA moves while SCL high
            if sda_now == 0:                            # START / repeated START
                if busy and last_scl_rise is not None:
                    out["tSU;STA"].append((i - last_scl_rise) * us)
                if not busy and last_stop is not None:
                    out["tBUF"].append((i - last_stop) * us)
                busy = True
                pending_start = i
            else:                                       # STOP
                if last_scl_rise is not None:
                    out["tSU;STO"].append((i - last_scl_rise) * us)
                busy = False
                last_stop = i
        elif d_sda and not scl_now and chip_sda:        # data change while SCL low
            if last_scl_fall is not None:
                out["tHD;DAT"].append((i - last_scl_fall) * us)
            sda_edge = i
        if d_scl:
            if scl_now:                                 # SCL rises
                if last_scl_fall is not None and busy:
                    out["tLOW"].append((i - last_scl_fall) * us)
                if sda_edge is not None:
                    out["tSU;DAT"].append((i - sda_edge) * 1e9 / clock)
                    sda_edge = None
                if rises and busy:
                    out["fSCL"].append(clock / (i - rises[-1]) / 1e3)
                rises.append(i)
                last_scl_rise = i
            else:                                       # SCL falls
                if pending_start is not None:
                    out["tHD;STA"].append((i - pending_start) * us)
                    pending_start = None
                elif last_scl_rise is not None and busy:
                    out["tHIGH"].append((i - last_scl_rise) * us)
                last_scl_fall = i
                sda_edge = None
            if d_sda and chip_sda and not scl_now:      # SDA and SCL in the same clock
                out["tHD;DAT"].append(0.0)
                sda_edge = i
        prev = v
    return out


def i2c_traffic(b, word):
    """A write of 3 bytes, a pointer write + repeated START + 3-byte read,
    a NAKed address; data with every bit pattern edge (00, FF, 55, AA)."""
    return [
        [word(0xA0, start=True), word(0x10), word(0x00), word(0xFF), word(0x55, stop=True)],
        [word(0xA0, start=True), word(0x10), word(0xA1, start=True), word(ack=True),
         word(ack=True), word(ack=False, stop=True)],
        [word(0x42 << 1, start=True, stop=True)],
        [word(0xA0, start=True), word(0xAA, stop=True)],
    ]


def i2c_run(clock, mode, prog="i2c_master", proposed=False, stretch=0, ticks=10, trace=None):
    from . import scenarios as sc
    from .periph import I2cTarget
    fmax = 100e3 if mode == "Sm" else 400e3
    div = div_max(clock, ticks, fmax)

    async def scen(b):
        b.gpio(I2cTarget(sc.SDA, sc.SCL, address=0x50, stretch=stretch))
        cfg = sc.i2c_cfg()
        cfg.clkdiv = div
        await b.setup(0, program(prog, proposed), 0, cfg)
        await b.start(1)
        for words in i2c_traffic(b, sc.i2c_word):
            await b.send(0, words, polls=10_000_000)
            await b.drain(0, len(words), polls=10_000_000)
            await b.run(30 * (div + 1))
    s = record(scen, clock)
    if trace is not None:
        trace.append(s)
    return f"CLKDIV {div} (one bit >= {ticks} ticks: header formula)", i2c_measure(s, sc.SDA, sc.SCL, clock)


for _mode in ("Sm", "Fm"):
    case("i2c", "i2c_master", f"{'Standard-mode 100 kHz' if _mode == 'Sm' else 'Fast-mode 400 kHz'}",
         _i2c_limits(_mode))(lambda clock, m=_mode: i2c_run(clock, m))


def i2c_stream_cfg(div=0):
    from . import scenarios as sc
    return EngineConfig(clkdiv=div, out_base=sc.SDA, out_count=2, set_base=sc.SCL, set_count=1,
                        in_base=sc.SDA, autopull=True, pull_thresh=15, push_thresh=5, timeout=400)


async def i2c_stream_xfer(b, words, polls=1_000_000, engine=0):
    """Play i2c_master-format words on i2c_stream (pemu.i2c_stream); returns
    per byte data << 1 | ACK bit."""
    from .i2c_stream import Encoder, decode
    enc = Encoder()
    marks = [enc.from_i2c_master_word(w) for w in words]
    tx, rx = enc.words(), []
    for i in range(0, len(tx), 4):
        await b.send(engine, tx[i:i + 4], polls=polls)
        rx += await b.drain(engine, len(tx[i:i + 4]), polls)
    return decode(rx, marks)


def i2c_stream_run(clock, mode, stretch=0, trace=None):
    from . import scenarios as sc
    from .periph import I2cTarget
    div = div_max(clock, 11, 100e3 if mode == "Sm" else 400e3)

    async def scen(b):
        b.gpio(I2cTarget(sc.SDA, sc.SCL, address=0x50, stretch=stretch))
        await b.setup(0, program("i2c_stream"), 0, i2c_stream_cfg(div))
        await b.start(1)
        for words in i2c_traffic(b, sc.i2c_word):
            await i2c_stream_xfer(b, words, polls=10_000_000)
            await b.run(30 * (div + 1))
    s = record(scen, clock)
    if trace is not None:
        trace.append(s)
    return f"CLKDIV {div} (one SCL period = 11 ticks: header formula)", i2c_measure(s, sc.SDA, sc.SCL, clock)


for _mode in ("Sm", "Fm"):
    case("i2c", "i2c_stream", f"{'Standard-mode 100 kHz' if _mode == 'Sm' else 'Fast-mode 400 kHz'}",
         _i2c_limits(_mode))(lambda clock, m=_mode: i2c_stream_run(clock, m))


# =====================================================================================
# UART (uart_tx, uart_tx_min) and Modbus RTU on uart_tx
# =====================================================================================

protocol("uart", "UART 8N1 transmitter", "MODBUS",
         notes="There is no official UART standard with timing limits. The bit-rate limit used is "
               "the one Modbus over Serial Line sets for any serial transmitter (section 3.2: "
               "better than 1% in transmission), measured at 115200 baud (the fastest common "
               "rate, where the CLKDIV rounding error is largest) and 9600 baud.")

UART_PIN = 12


def uart_frames(s, pin, clock, bit):
    """Decode 8N1-ish frames from edges: per frame, the start-bit length,
    the data-bit run boundaries and the stop/idle length after the last
    data bit. Returns (bit lengths in clocks, stop lengths in clocks, gaps)."""
    r = runs(s, pin)
    bits, stops = [], []
    edges_ = [(st, lv) for lv, st, n in r][1:]
    # Every edge must sit on a multiple of the bit time from its frame's start edge.
    i = 0
    frame_starts = []
    prev_level = r[0][0]
    t_ready = 0
    for k, (level, start, n) in enumerate(r):
        if level == 0 and start >= t_ready and k > 0:
            frame_starts.append(start)
            t_ready = start + round(9.5 * bit)
    out_bits, out_stop = [], []
    for j, f0 in enumerate(frame_starts):
        f_end = f0 + 10 * bit
        es = [t for t, lv in edges(s, pin, f0, min(len(s), f_end + 1))]
        es = [f0] + es
        # bit boundaries: measured distance between consecutive edges / nominal count
        for a, b_ in zip(es, es[1:]):
            nb = max(1, round((b_ - a) / bit))
            out_bits.append((b_ - a) / nb)
        # stop: high time from the end of bit 8 to the next start (or trace end)
        nxt = frame_starts[j + 1] if j + 1 < len(frame_starts) else None
        if nxt is not None:
            out_stop.append(nxt - (f0 + 9 * bit))
    return frame_starts, out_bits, out_stop


def uart_run(clock, baud, prog="uart_tx", proposed=False, data=None, dma=True, cfg_extra=None):
    from . import scenarios as sc
    div = div_rate(clock, 8, baud)
    data = data if data is not None else [0x55, 0x00, 0xFF, 0x01, 0x80, 0xAA, 0x0F, 0xF0]

    async def scen(b):
        kw = dict(clkdiv=div, out_base=UART_PIN, set_base=UART_PIN, set_count=1, out_right=True)
        if prog.startswith("uart_tx_min"):
            kw["pull_thresh"] = 8
        else:
            kw["x"] = 7
        if cfg_extra:
            kw.update(cfg_extra)
        await b.setup(0, program(prog, proposed), 0, EngineConfig(**kw))
        await b.write(A_PIN_SET, 1 << UART_PIN)
        await b.ram_write(0, data)
        await b.start(1)
        await b.dma(0, 0, len(data))         # back to back: the worst case for stop bits
        await b.run(12 * len(data) * 8 * (div + 1) + 100)
    s = record(scen, clock)
    return div, s


def uart_measure(clock, baud, prog="uart_tx"):
    div, s = uart_run(clock, baud, prog)
    bit = 8 * (div + 1)
    starts, bits, stops = uart_frames(s, UART_PIN, clock, bit)
    rate_err = [(clock / b - baud) / baud * 100 for b in bits]
    return (f"CLKDIV {div} ({bit} clocks a bit, {clock / bit:.0f} baud), {len(starts)} bytes by DMA",
            {"bit rate error": rate_err, "stop bits": [x / bit for x in stops],
             "frames decoded": [len(starts)]})


def _uart_limits(nbytes=8):
    return [Limit("bit rate error", -1.0, 1.0, "%", "MODBUS", "3.2 Data Signaling Rates",
                  "every bit of every frame, measured edge to edge"),
            Limit("stop bits", 1.0, None, "bits", "MODBUS", "2.5.1 (character format)",
                  "high time between the last data bit and the next start bit"),
            Limit("frames decoded", nbytes, nbytes, "count", "MODBUS", "2.5.1",
                  "start bit, 8 data bits, stop bit found at the nominal positions")]


for _prog in ("uart_tx", "uart_tx_min"):
    for _baud in (115200, 9600):
        case("uart", _prog, f"{_baud} baud", _uart_limits())(
            lambda clock, p=_prog, bd=_baud: uart_measure(clock, bd, p))


protocol("modbus", "Modbus RTU (uart_tx as the client's transmitter)", "MODBUS",
         notes="The stacked Modbus check (pemu.stacked) sends requests through uart_tx, which "
               "makes 8N1 characters; the 8N2 character Modbus asks for without parity comes "
               "only from the host spacing the characters 11 bits apart. Measured here both "
               "ways: as the stacked check sends (host-paced, one character every 11 bit "
               "times), and fed by DMA as a real client would send a frame without gaps.")


def modbus_measure(clock, paced, prog="uart_tx", proposed=False, trace=None):
    from . import scenarios as sc
    from .stacked import MB_READ
    baud = 19200                                       # Modbus's required default (3.2)
    div = div_rate(clock, 8, baud)
    bit = 8 * (div + 1)
    char = 11 * bit

    async def scen(b):
        kw = dict(clkdiv=div, out_base=UART_PIN, set_base=UART_PIN, set_count=1, out_right=True,
                  x=7)
        await b.setup(0, program(prog, proposed), 0, EngineConfig(**kw))
        await b.write(A_PIN_SET, 1 << UART_PIN)
        await b.start(1)
        await b.run(4 * char)
        for _ in range(2):
            if paced:
                await b.stream(0, MB_READ, char)
            else:
                await b.ram_write(0, MB_READ)
                await b.dma(0, 0, len(MB_READ))
            await b.run(len(MB_READ) * char + 5 * char)
    s = record(scen, clock)
    if trace is not None:
        trace.append(s)
    starts, bits, stops = uart_frames(s, UART_PIN, clock, bit)
    in_frame = [x / bit for x in stops if x < 3.5 * 11 * bit]
    gaps_char = [(x - 2 * bit) / char for x in stops if x < 3.5 * 11 * bit]   # silence beyond 2 stop bits
    return (f"19200 baud, CLKDIV {div}, request 11 03 00 6B 00 03 76 87 "
            f"{'host-paced, 1 char / 11 bits' if paced else 'by DMA'}",
            {"stop bits (no parity)": in_frame, "inter-character silence": gaps_char})


_modbus_limits = [
    Limit("stop bits (no parity)", 2.0, None, "bits", "MODBUS",
          "2.5.1 RTU Transmission Mode ('the use of no parity requires 2 stop bits')"),
    Limit("inter-character silence", None, 1.5, "chars", "MODBUS",
          "2.5.1.1 MODBUS Message RTU Framing (t1.5)"),
]
case("modbus", "uart_tx", "stacked check: host-paced", _modbus_limits)(
    lambda clock: modbus_measure(clock, True))
case("modbus", "uart_tx", "frame by DMA (no host pacing)", _modbus_limits)(
    lambda clock: modbus_measure(clock, False))


# =====================================================================================
# WS2812B (ws2812, ws2812_bridge)
# =====================================================================================

protocol("ws2812", "WS2812B LED data", "WS2812B-V5",
         notes="The program comments cite the earlier WS2812 and WS2812B datasheets (+-150 ns "
               "windows). The current WS2812B is the V5 part, whose datasheet narrows T0H and "
               "makes every low time 580 ns to 1 us. Both are checked; the V5 table is the "
               "one parts bought today follow. The reset (latch) low is the host's to make "
               "with ws2812 (the line stays low while the TX FIFO is empty); with "
               "ws2812_bridge it is the DMX frame spacing.")

LED_PIN = 13


def ws_bits(s, pin, clock, end_gap_ns=5000):
    """[(high ns, low ns or None)] per bit, and the reset lows between frames (us)."""
    r = runs(s, pin)
    ns = 1e9 / clock
    bits, resets = [], []
    for k, (lv, st, n) in enumerate(r):
        if lv != 1 or k == 0 or k == len(r) - 1:
            continue
        low = r[k + 1][2] if k + 1 < len(r) else None
        if low is not None and (k + 1 == len(r) - 1 or low * ns > end_gap_ns):
            if k + 1 < len(r) - 1:
                resets.append(low * ns / 1000)
            low = None                       # the last bit of a frame: its low is the reset
        bits.append((n * ns, low * ns if low is not None else None))
    return bits, resets


def ws_measure(bits, resets, v5=True):
    hs = sorted({h for h, _ in bits})
    split = (hs[0] + hs[-1]) / 2 if len(hs) > 1 else 550
    out = {"T0H": [], "T1H": [], "T0L": [], "T1L": [], "TH+TL": [], "RES": resets}
    for h, l in bits:
        one = h > split
        out["T1H" if one else "T0H"].append(h)
        if l is not None:
            out["T1L" if one else "T0L"].append(l)
            out["TH+TL"].append(h + l)
    return out


def _ws_limits(v5, res=True):
    if v5:
        d, w = "WS2812B-V5", "'Data transfer time' table"
        L = [Limit("T0H", 220, 380, "ns", d, w), Limit("T1H", 580, 1000, "ns", d, w),
             Limit("T0L", 580, 1000, "ns", d, w), Limit("T1L", 580, 1000, "ns", d, w)]
        if res:
            L.append(Limit("RES", 280, None, "us", d, w))
        return L
    d, w = "WS2812B", "'Data transfer time' table (typ +-150 ns)"
    L = [Limit("T0H", 250, 550, "ns", d, w), Limit("T1H", 650, 950, "ns", d, w),
         Limit("T0L", 700, 1000, "ns", d, w), Limit("T1L", 300, 600, "ns", d, w),
         Limit("TH+TL", 650, 1850, "ns", d, w + " (1.25 us +-600 ns)")]
    if res:
        L.append(Limit("RES", 50, None, "us", d, w))
    return L


_WS_CACHE = {}


def ws2812_trace(clock, prog="ws2812", proposed=False):
    key = (clock, prog, proposed)
    if key in _WS_CACHE:
        return _WS_CACHE[key]
    div = div_rate(clock, 1, 1 / 120e-9)             # 120 ns ticks (header: CLKDIV 5 at 50 MHz)
    data = [0x00, 0xFF, 0x55, 0xAA, 0x0F, 0xF0, 0x01, 0x80, 0x5A]

    async def scen(b):
        cfg = EngineConfig(clkdiv=div, side_base=LED_PIN, autopull=True, pull_thresh=8,
                           out_base=LED_PIN if prog == "ws2812" else 0)
        await b.setup(0, program(prog, proposed), 0, cfg)
        await b.ram_write(0, [x << 8 for x in data])
        await b.start(1)
        await b.dma(0, 0, len(data))
        await b.run(12 * 8 * len(data) * (div + 1) + 400)
    s = record(scen, clock)
    _WS_CACHE[key] = (div, s)
    return div, s


def ws2812_measure(clock, v5, prog="ws2812", proposed=False):
    div, s = ws2812_trace(clock, prog, proposed)
    bits, _ = ws_bits(s, LED_PIN, clock)
    return (f"CLKDIV {div} ({div + 1} clocks a tick, {(div + 1) * 1e9 / clock:.1f} ns), "
            f"9 GRB bytes by DMA", ws_measure(bits, [], v5))


_BRIDGE_CACHE = {}


def bridge_measure(clock, v5):
    """ws2812_bridge fed by dmx_bridge_rx from a DMX source with random timing
    inside E1.11 (pemu.dmx_bridge), 3 frames. 50 MHz only: the pair is
    written for 50 MHz (dmx_bridge_rx counts 200-clock DMX bits)."""
    if "t" not in _BRIDGE_CACHE:
        from . import dmx_bridge as db
        rng, first, count, base, frames = db.random_case(7, 3)
        rec = []

        async def scen(b):
            r = Rec(b)
            await db.run(b, frames, first, count, rng, base=base,
                         junk=3 * (count + 12) + 16, trace=r)
            rec.append(r.s)
        record(scen, clock)
        _BRIDGE_CACHE["t"] = rec[0]
    s = _BRIDGE_CACHE["t"]
    bits, resets = ws_bits(s, LED_PIN, clock)
    return "CLKDIV 5 (bridge setup), 3 DMX frames", ws_measure(bits, resets, v5)


for _v5 in (True, False):
    _lab = "WS2812B V5 limits" if _v5 else "earlier WS2812B limits"
    case("ws2812", "ws2812", _lab, _ws_limits(_v5, res=False))(
        lambda clock, v=_v5: ws2812_measure(clock, v))
    case("ws2812", "ws2812_bridge", _lab, _ws_limits(_v5), clocks=(50e6,))(
        lambda clock, v=_v5: bridge_measure(clock, v))


# =====================================================================================
# 1-Wire (onewire) against the DS18B20
# =====================================================================================

protocol("onewire", "1-Wire bus master", "DS18B20",
         notes="Write-slot and reset timing are measured on the wire. The two read-side times "
               "are probed: a device model holds the line low for a chosen time after each "
               "read slot starts (or answers a reset with a chosen presence pulse) and the "
               "tool reads back what the program saw. The read sample must come before the "
               "DS18B20's data stops being valid (tRDV, 15 us after the slot starts); the "
               "datasheet adds that the pull-up's rise time and the master's own sampling "
               "delay come out of the same 15 us (Figure 12), so the margin here is what is "
               "left for the board's rise time.")


class OneWireProbe:
    """A 1-Wire device for timing probes. On a reset it waits `pd_high` us
    and pulls low for `pd_low` us (presence). In each later slot it holds
    the line low until `hold[k]` clocks after the slot's falling edge."""

    def __init__(self, pin, clock, pd_high=30, pd_low=120, hold=()):
        self.pin, self.us = pin, clock / 1e6
        self.pd_high, self.pd_low = pd_high, pd_low
        self.hold = list(hold)
        self.prev, self.t, self.fell = 1, 0, None
        self.until, self.from_ = -1, -1
        self.k = 0
        self.armed = False        # slots count only after the first presence pulse

    def step(self, wires):
        v = (wires >> self.pin) & 1
        t = self.t
        if self.until >= 0 and t > self.until and self.fell is None:
            self.armed = True
        if self.prev == 1 and v == 0 and not (self.from_ <= t <= self.until):
            self.fell = t
            if self.armed and self.k < len(self.hold):
                self.from_, self.until = t, t + self.hold[self.k]
                self.k += 1
        if self.prev == 0 and v == 1 and self.fell is not None and t - self.fell > 400 * self.us:
            # end of a reset pulse: answer with presence
            self.from_ = t + round(self.pd_high * self.us)
            self.until = self.from_ + round(self.pd_low * self.us)
            self.fell = None
        self.prev = v
        self.t += 1
        return int(self.from_ <= t < self.until) << self.pin


def _ow_cfg(div):
    from .scenarios_ext import ow_cfg
    return ow_cfg(div)


def onewire_measure(clock, prog="onewire", proposed=False):
    from .periph_ext import OneWireDevice
    from .scenarios_ext import OW_PIN, ow_transaction
    div = div_rate(clock, 1, 1e6)                     # one tick = 1 us
    pin = OW_PIN
    res = {}

    async def traffic(b):                             # READ ROM + read 8 bytes + MATCH ROM ...
        dev = b.gpio(OneWireDevice(pin, clock / 1e6))
        await b.setup(0, program(prog, proposed), 0, _ow_cfg(div))
        await b.start(1)
        present, rom = await ow_transaction(b, [0x33], 8, 10_000_000)
        res["rom ok"] = present and rom == dev.rom
        await ow_transaction(b, [0xCC, 0x44, 0x00, 0xFF, 0x55, 0xAA], 0, 10_000_000)
        await b.run(200 * (div + 1))
    s = record(traffic, clock)
    us = 1e6 / clock
    oe = OE(pin)
    lows = [(st, n) for lv, st, n in runs(s, oe) if lv == 1]       # chip pulling low
    out = {"tRSTL": [], "tRSTH": [], "tLOW0": [], "tLOW1": [], "slot period": [], "tREC": []}
    resets = [st for st, n in lows if n * us > 400]
    for st, n in lows:
        if n * us > 400:
            out["tRSTL"].append(n * us)
    starts = [st for st, n in lows if n * us <= 400]
    for st, n in lows:
        if n * us <= 400:
            out["tLOW0" if n * us > 15 else "tLOW1"].append(n * us)
    for (st, n) in lows:
        if n * us > 400:
            nxt = [x for x in starts if x > st]
            if nxt:
                out["tRSTH"].append((nxt[0] - (st + n)) * us)
    for a, b_ in zip(starts, starts[1:]):
        if not any(a < r < b_ for r in resets):
            out["slot period"].append((b_ - a) * us)
    # recovery: wire high before each slot start (after the previous slot's low)
    wr = runs(s, pin)
    for lv, st, n in wr:
        if lv == 1 and st + n in starts and st > 0:
            out["tREC"].append(n * us)

    # read sample time: one read byte per probe value, 8 bits
    def probe_run(holds_clk, pd_high=30, pd_low=120):
        got = {}

        async def scen(b):
            b.gpio(OneWireProbe(pin, clock, pd_high, pd_low, hold=[0] * 8 + list(holds_clk)))   # 8 write slots of 0xCC first
            await b.setup(0, program(prog, proposed), 0, _ow_cfg(div))
            await b.start(1)
            present, data = await ow_transaction(b, [0xCC], len(holds_clk) // 8, 10_000_000)
            got["present"], got["data"] = present, data
        record(scen, clock)
        return got
    c_us = clock / 1e6
    coarse = [round((12 + 0.5 * k) * c_us) for k in range(8)]       # 12.0 .. 15.5 us
    g = probe_run(coarse)
    # bit k = 1: the line had been released when the program sampled it, so
    # the sample came after hold k; the first 0 bounds it from above
    bits = [(g["data"][0] >> k) & 1 for k in range(8)]
    first_zero = next((k for k, x in enumerate(bits) if x == 0), None)
    if first_zero is None:
        sample = 15.5 + 1e-3                                       # after every probe: > 15.5 us
    elif first_zero == 0:
        sample = 12.0                                              # at or before 12 us
    else:
        lo_c = coarse[first_zero - 1]
        step = max(1, round(0.5 * c_us / 32))
        fine = [lo_c + k * step for k in range(1, 33)]
        g2 = probe_run(fine)
        fb = [(g2["data"][j // 8] >> (j % 8)) & 1 for j in range(32)]
        f0 = next((k for k, x in enumerate(fb) if x == 0), 31)
        sample = fine[f0] / c_us          # the shortest hold the program still reads as low
    out["read sample point"] = [sample]
    # presence: the earliest-ending and the latest-starting DS18B20 presence pulses
    early = probe_run([], pd_high=15, pd_low=60)["present"]
    late = probe_run([], pd_high=60, pd_low=60)["present"]
    out["presence seen (early device)"] = [int(early)]
    out["presence seen (late device)"] = [int(late)]
    return f"CLKDIV {div} (1 us ticks); READ ROM, writes of 00 FF 55 AA, probes", out


_ow_limits = [
    Limit("tRSTL", 480, None, "us", "DS18B20", "AC Electrical Characteristics"),
    Limit("tRSTH", 480, None, "us", "DS18B20", "AC Electrical Characteristics"),
    Limit("tLOW0", 60, 120, "us", "DS18B20", "AC Electrical Characteristics"),
    Limit("tLOW1", 1, 15, "us", "DS18B20", "AC Electrical Characteristics"),
    Limit("slot period", 61, None, "us", "DS18B20", "AC Electrical Characteristics",
          "tSLOT >= 60 us plus tREC >= 1 us between slots"),
    Limit("tREC", 1, None, "us", "DS18B20", "AC Electrical Characteristics"),
    Limit("read sample point", None, 15, "us", "DS18B20",
          "AC Electrical Characteristics (tRDV) and 'Read Time Slots', Figure 12",
          "the first hold time the program reads as released, after the slot's falling edge"),
    Limit("presence seen (early device)", 1, 1, "count", "DS18B20",
          "AC Electrical Characteristics (tPDHIGH 15 us, tPDLOW 60 us: low 15-75 us)"),
    Limit("presence seen (late device)", 1, 1, "count", "DS18B20",
          "AC Electrical Characteristics (tPDHIGH 60 us, tPDLOW 60 us: low 60-120 us)"),
]
case("onewire", "onewire", "standard speed", _ow_limits)(lambda clock: onewire_measure(clock))


# =====================================================================================
# shared helpers for clocked buses
# =====================================================================================

_TRACES = {}


def cached(key, scen):
    """Run a scenario once per process and keep its trace (clock-independent
    when CLKDIV does not depend on the clock)."""
    if key not in _TRACES:
        _TRACES[key] = record(scen, None)
    return _TRACES[key]


def setup_hold(s, clk, data, active=1, mask=None):
    """For each `active` edge of `clk` (1 = rising): clocks since the last
    change of `data` (setup) and until the next one (hold). `mask`: count
    only data edges where trace bit `mask` (an OE bit) is 1."""
    ce = [i for i, v in edges(s, clk) if v == active]
    de = [i for i, v in edges(s, data) if mask is None or (s[i] >> mask) & 1]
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


def clk_periods(s, clk):
    ce = [i for i, v in edges(s, clk) if v == 1]
    return [b - a for a, b in zip(ce, ce[1:])]


def high_low(s, clk, burst_gap=None):
    r = inner_runs(s, clk)
    hi = [n for lv, st, n in r if lv == 1 and (burst_gap is None or n < burst_gap)]
    lo = [n for lv, st, n in r if lv == 0 and (burst_gap is None or n < burst_gap)]
    return hi, lo


# =====================================================================================
# CAN 2.0B (can_tx)
# =====================================================================================

protocol("can", "CAN 2.0 transmitter", "CAN20",
         notes="The host adds the stuff bits (sw/pemu/can.py) and the program plays the bits "
               "with its own bit timing, so the stuffing rule is checked on the wire as sent. "
               "The sample point (tick 19 of 25, 76%) is in the program, not on the wire; the "
               "tool checks that the 25-tick bit fits the specification's 8-25 time quanta "
               "with one tick as the quantum.")


def can_measure(clock, rate=1e6):
    from . import scenarios_ext as ext
    div = div_rate(clock, 25, rate)                    # 25 ticks a bit

    async def scen(b):
        orig = ext.CAN_DIV, ext.CAN_BIT
        ext.CAN_DIV, ext.CAN_BIT = div, 25 * (div + 1)
        try:
            await ext.can_tx(b)
        finally:
            ext.CAN_DIV, ext.CAN_BIT = orig
    s = record(scen, clock)
    bit = 25 * (div + 1)
    pin = ext.CAN_TXD
    r = runs(s, pin)
    out = {"bit rate": [], "bit rate error": [], "bit time quanta": [25],
           "same-level run (stuffed fields)": [], "recessive before SOF": []}
    # every run on TXD is a whole number of bits
    for lv, st, n in r[1:-1]:
        k = max(1, round(n / bit))
        if k > 10:                                 # bus idle between frames, not bits
            continue
        out["bit rate"].append(clock / (n / k) / 1e3)
        out["bit rate error"].append((clock / (n / k) - rate) / rate * 100)
    # frames: SOF = first falling edge after >= 11 recessive bits; stuffed region = SOF up to
    # the CRC delimiter: 1 + 11 + 3 + 4 + 8 * dlc + 15 bits (standard frames)
    from .can import frame_bits
    frames = [(0x123, b"PEMU"), (0x000, b"\x00\x00\xff\xff\x00"), (0x7FF, b"")]
    sofs = [st for k, (lv, st, n) in enumerate(r) if lv == 0 and k > 0 and r[k - 1][2] >= 10 * bit]
    for sof, (ident, data) in zip(sofs, frames):
        n_unstuffed = 1 + 11 + 3 + 4 + 8 * len(data) + 15
        levels = [(s[sof + int((k + 0.5) * bit)] >> pin) & 1 for k in range(n_unstuffed * 5 // 4 + 8)]
        # walk stuffed bits until n_unstuffed real bits have gone by
        run_v, run_n, real, k, longest = None, 0, 0, 0, 0
        while real < n_unstuffed:
            v = levels[k]
            if run_n == 5:                        # this is a stuff bit
                run_v, run_n = v, 1
            else:
                run_n = run_n + 1 if v == run_v else 1
                run_v = v
                real += 1
            longest = max(longest, run_n)
            k += 1
        out["same-level run (stuffed fields)"].append(longest)
    for k, (lv, st, n) in enumerate(r):
        if lv == 0 and k > 1 and r[k - 1][0] == 1 and r[k - 1][2] >= 7 * bit:
            out["recessive before SOF"].append(r[k - 1][2] / bit)
    return f"CLKDIV {div} ({bit} clocks a bit); frames 0x123, 0x000, 0x7FF", out


_can_limits = [
    Limit("bit rate", None, 1000, "kHz", "CAN20", "Part B, 1 Introduction ('bitrates up to 1 Mbit/s')",
          "kbit/s, from every run on TXD"),
    Limit("bit time quanta", 8, 25, "TQ", "CAN20", "Part B, 10 Bit Timing Requirements",
          "one engine tick as the time quantum"),
    Limit("same-level run (stuffed fields)", None, 5, "bits", "CAN20", "Part B, 6 Coding (bit stuffing)",
          "SOF to the end of the CRC sequence"),
    Limit("recessive before SOF", 11, None, "bits", "CAN20",
          "Part B, 3.2.1 (ACK delimiter + 7 EOF bits) and 3.2.5 (3-bit INTERMISSION)",
          "recessive bits before each frame the chip starts"),
    Limit("bit rate error", -1.58, 1.58, "%", "CAN20", "Part B, 9 Oscillator Tolerance",
          "against the nominal rate the program's CLKDIV table gives"),
]
case("can", "can_tx", "1 Mbit/s", _can_limits)(lambda clock: can_measure(clock, 1e6))
case("can", "can_tx", "500 kbit/s", _can_limits)(lambda clock: can_measure(clock, 500e3))


# =====================================================================================
# USB low speed (usb_ls_tx, usb_ls_dev)
# =====================================================================================

protocol("usb", "USB low-speed transmitter and device", "USB20",
         notes="USB low speed is 1.5 Mbit/s +-1.5%. Both programs are written for 50 MHz (33 "
               "clocks a bit). At 66 MHz usb_ls_tx's 3-tick bit can give 42 or 45 clocks "
               "(1.571 or 1.467 Mbit/s) and usb_ls_dev's 33-tick bit 33 or 66 clocks: no CLKDIV "
               "is inside +-1.5%, so a 66 MHz chip cannot speak USB with these programs.")


def usb_line(s, dp, dm, bit_clocks, clock, chip_only=None):
    """Bit rates and EOP widths from the D+/D- pair. A state is J, K or SE0."""
    def st(v):
        p, m = (v >> dp) & 1, (v >> dm) & 1
        return "SE0" if p == m == 0 else ("J" if m else "K") if p != m else "SE1"   # low speed: J = D- high
    seq, start, cur = [], 0, st(s[0])
    for i in range(1, len(s)):
        x = st(s[i])
        if x != cur:
            seq.append((cur, start, i - start))
            cur, start = x, i
    seq.append((cur, start, len(s) - start))
    rates, eops = [], []
    for k, (x, a, n) in enumerate(seq[1:-1], 1):
        if chip_only is not None and not chip_only(a):
            continue
        if x in ("J", "K") and seq[k - 1][0] in ("J", "K") and seq[k + 1][0] in ("J", "K", "SE0"):
            nb = round(n / bit_clocks)
            if 1 <= nb <= 7:
                rates.append(clock / (n / nb) / 1e6)
        if x == "SE0" and n < 4 * bit_clocks:
            eops.append(n / clock * 1e6)
    return seq, rates, eops


def usb_tx_measure(clock):
    from . import scenarios as sc
    div = 10 if clock == 50e6 else div_rate(clock, 3, 1.5e6)

    async def scen(b):
        orig = sc.usb_tx_cfg
        sc.usb_tx_cfg = lambda: EngineConfig(clkdiv=div, out_base=sc.USB_DP, set_base=sc.USB_DP,
                                             out_count=2, set_count=2, autopull=True, y=3)
        orig_bit = sc.USB_BIT
        sc.USB_BIT = 3 * (div + 1)
        try:
            await sc.usb_ls_tx(b) if clock == 50e6 else await _usb_tx_free(b, sc)
        finally:
            sc.usb_tx_cfg, sc.USB_BIT = orig, orig_bit
    s = record(scen, clock)
    bit = 3 * (div + 1)
    _, rates, eops = usb_line(s, sc.USB_DP, sc.USB_DM, bit, clock)
    return f"CLKDIV {div} ({bit} clocks a bit); SETUP, DATA0, ACK, DATA1", \
        {"data rate": rates, "EOP SE0": eops}


async def _usb_tx_free(b, sc):
    """usb_ls_tx without the 50 MHz monitor (which assumes 33-clock bits)."""
    from . import usb
    await b.setup(0, program("usb_ls_tx"), 0, sc.usb_tx_cfg())
    words = []
    for p in sc.usb_example_packets():
        words += usb.to_words(usb.encode(p))
    await b.ram_write(0, words)
    await b.start(1)
    await b.dma(0, 0, len(words))
    await b.run(8 * len(words) * sc.USB_BIT + 200)


def usb_dev_measure(clock):
    from . import usbdev
    from .usbhost import UsbLsHost

    async def scen(b):
        await usbdev.usb_device_enum(b, seed=1, latency=2000, timing=usbdev.SHORT_TIMING)
    s = cached("usb_ls_dev", scen)
    dp, dm = usbdev.DP, usbdev.DM
    chip = lambda i: (s[i] >> OE(dp)) & 1
    seq, rates, eops = usb_line(s, dp, dm, 33, clock, chip_only=chip)
    # inter-packet delay: host EOP's SE0->J to the chip's first K
    delays = []
    for k in range(1, len(seq) - 1):
        x, a, n = seq[k]
        if x == "J" and seq[k - 1][0] == "SE0" and not chip(seq[k - 1][1]) \
                and seq[k + 1][0] == "K" and chip(seq[k + 1][1]):
            delays.append(n / 33)
    return "CLKDIV 0 (33 clocks a bit); Linux-order enumeration (pemu.usbdev, short resets)", \
        {"data rate": rates, "EOP SE0": eops, "response inter-packet delay": delays}


_usb_limits = [Limit("data rate", 1.4775, 1.5225, "MHz", "USB20", "7.1.11 and Table 7-10 (TLDRATE)",
                     "Mbit/s, from every J/K run"),
               Limit("EOP SE0", 1.25, 1.50, "us", "USB20", "Table 7-10 (TLEOPT)")]
case("usb", "usb_ls_tx", "1.5 Mbit/s", _usb_limits)(usb_tx_measure)
case("usb", "usb_ls_dev", "enumeration", _usb_limits + [
    Limit("response inter-packet delay", 2, 6.5, "bits", "USB20",
          "7.1.18.1 (at least 2 bit times; TRSPIPD1 6.5 bit times, detachable cable)",
          "host EOP SE0-to-J to the device's first J-to-K")], clocks=(50e6,))(usb_dev_measure)


# =====================================================================================
# DALI (dali): forward frames
# =====================================================================================

protocol("dali", "DALI application controller (forward frames)", "AN1465",
         notes="IEC 62386-101 is not public. The limits come from Microchip AN1465, which "
               "quotes them: 1200 bit/s +-10% (Te = 416.67 us, so a half bit within "
               "378.8-463.0 us), at least 22 Te between two forward frames and between a "
               "backward frame and the next forward frame.")


def dali_measure(clock):
    from .more import dali as md
    div = div_rate(clock, 16, 2 * 1200)                # 16 ticks a half bit

    async def scen(b):
        gear = md.DaliGear(md.DALI_PIN, 16 * (div + 1), address=3)
        await md.dali_setup(b, gear, div)
        for word in (md.forward(3, md.QUERY_ACTUAL_LEVEL), md.forward(3, 0x55, command=False),
                     md.forward(5, md.QUERY_ACTUAL_LEVEL)):
            await md.transact(b, word, polls=10_000_000)
        await b.run(30 * 16 * (div + 1))
    s = record(scen, clock)
    pin = md.DALI_PIN
    us = 1e6 / clock
    te_nom = 16 * (div + 1)
    chip = [(st, n) for lv, st, n in runs(s, OE(pin)) if lv == 1]    # chip pulling low
    halves = []
    for st, n in chip:
        k = round(n / te_nom)
        if 1 <= k <= 2:
            halves.append(n / k * us)
    # forward frames: chip activity bursts; frame start = first chip low after > 10 Te of no chip low
    starts, ends = [], []
    for st, n in chip:
        if not ends or st - ends[-1] > 10 * te_nom:
            starts.append(st)
            ends.append(st + n)
        else:
            ends[-1] = st + n
    # end of each frame on the bus incl. a backward frame: last wire low before the next start
    wl = [(st, n) for lv, st, n in runs(s, pin) if lv == 0]
    gaps = []
    for k in range(1, len(starts)):
        prev_low_end = max(st + n for st, n in wl if st + n <= starts[k])
        # a forward frame ends with its last bit; the stop condition is part of the gap
        gaps.append((starts[k] - prev_low_end) / te_nom * (te_nom * us) / 416.67)
    rate = [1e6 / (2 * h) for h in halves]
    return (f"CLKDIV {div} (Te = {te_nom} clocks = {te_nom * us:.2f} us); 3 forward frames, the first answered",
            {"half bit (Te)": halves, "bit rate": rate, "idle before forward frame": gaps})


case("dali", "dali", "1200 bit/s", [
    Limit("bit rate", 1080, 1320, "Hz", "AN1465", "'DALI Transmission' and 'Timing' (1200 bps +-10%)",
          "bit/s, from every half bit the chip drives"),
    Limit("half bit (Te)", 378.8, 463.0, "us", "AN1465", "'Timing' (Te = 416.67 us; +-10% rate)",
          "derived: 1 / (2 x 1320) to 1 / (2 x 1080)"),
    Limit("idle before forward frame", 22, None, "Te", "AN1465",
          "'Timing' (22 Te between forward frames and after a backward frame)",
          "in nominal Te of 416.67 us, from the last low on the bus"),
])(dali_measure)


# =====================================================================================
# LIN 2.2A (lin): responder
# =====================================================================================

protocol("lin", "LIN 2.2A responder (slave)", "LIN2.2A",
         notes="The node does not resynchronise to the sync byte: it sends with its own "
               "16-tick bit, so its bit rate must be within FTOL_RES_SLAVE (1.5%) of nominal. "
               "The commander model (pemu.more.lin) sends a 13-bit break and checks TFrame.")


def lin_measure(clock):
    from .more import lin as ml
    div = div_rate(clock, 16, 19200)
    bit_cmd = round(clock / 19200)

    async def scen(b):
        cmd = ml.LinCommander(ml.LIN_PIN, bit_cmd, tol=0.015)   # nominal 19200 baud
        b.gpio(cmd)
        cfg = ml.lin_cfg(ml.NODE_PID)
        cfg.clkdiv = div
        await b.setup(0, program("lin"), 0, cfg)
        await b.start(1)
        data = [0x00, 0xFF, 0x55, 0xAA, 0x01, 0x80, 0x0F, 0xF0]
        await ml.lin_load(b, data)
        cmd.run([{"pid": ml.NODE_PID, "len": 8}])
        await b.run_until(lambda: cmd.idle, limit=4_000_000)
        assert cmd.results[-1]["bytes"] == data + [ml.checksum(ml.NODE_PID, data)], cmd.results
        assert not cmd.errors, cmd.errors
        scen.res = cmd.results[-1]
    s = record(scen, clock)
    pin = ml.LIN_PIN
    tb = clock / 19200                                 # nominal bit in clocks
    chip = [(st, n) for lv, st, n in runs(s, OE(pin)) if lv == 1]
    bit_node = 16 * (div + 1)
    rates = []
    for st, n in chip:
        k = max(1, round(n / bit_node))
        rates.append((clock / (n / k) - 19200) / 19200 * 100)
    # response: from the end of the PID's stop bit to the end of the checksum's stop bit
    w = runs(s, pin)
    lows = [(st, n) for lv, st, n in w if lv == 0]
    brk = next(st for st, n in lows if n > 11 * tb)
    t_pid_end = brk + 34 * tb                          # nominal header (break 13 + delim 1 + 2 bytes)
    first_chip = chip[0][0]
    byte_starts = []
    for st, n in chip:
        if not byte_starts or st - byte_starts[-1] >= 9.5 * bit_node:
            byte_starts.append(st)
    resp_end = byte_starts[-1] + 10 * bit_node      # end of the checksum's stop bit
    n_data = 8
    t_resp = (resp_end - t_pid_end) / (10 * (n_data + 1) * tb)   # eq. (4): 10 (NData + 1) TBit
    space = (first_chip - t_pid_end) / tb
    return (f"CLKDIV {div} ({bit_node} clocks a bit, {clock / bit_node:.0f} baud); 8 data bytes",
            {"bit rate error": rates, "TResponse / TResponse_Nominal": [t_resp],
             "response space": [space]})


case("lin", "lin", "19200 baud", [
    Limit("bit rate error", -1.5, 1.5, "%", "LIN2.2A", "Table 6.1, Param 2 (FTOL_RES_SLAVE < 1.5%)",
          "the node's own bit, from every run it drives"),
    Limit("TResponse / TResponse_Nominal", None, 1.4, "x", "LIN2.2A", "2.3.2 Frame length, eq. (7)",
          "measured from the nominal end of the header"),
    Limit("response space", 0, None, "bits", "LIN2.2A", "2.3 (response space between header and response)"),
])(lin_measure)


# =====================================================================================
# I2S (i2s)
# =====================================================================================

protocol("i2s", "I2S transmitter (master mode)", "I2S",
         notes="Philips I2S bus specification (Feb. 1986, revised June 1996), Table 1. Times are "
               "relative to the bit clock period T.")
DOCS["I2S"] = "Philips Semiconductors, I2S bus specification (Feb. 1986, revised June 5, 1996), Table 1"


def i2s_measure(clock):
    from .more import i2s as mi

    async def scen(b):
        words = mi.samples(64)
        await mi.i2s_setup(b, words, count=64)
        await b.run(40 * mi.FRAME_CLOCKS)
    s = cached("i2s", scen)
    T = mi.BIT_CLOCKS
    hi, lo = high_low(s, mi.BCLK, burst_gap=T)
    out = {"tHC / T": [h / T for h in hi], "tLC / T": [l / T for l in lo]}
    for name, pin in (("SD", mi.SD), ("WS", mi.WS)):
        st, hd = setup_hold(s, mi.BCLK, pin, active=1)
        # delay from the previous rising edge = T - setup
        out[f"{name} delay tdtr / T"] = [(T - x) / T for x in st if x <= T]
        out[f"{name} hold thtr"] = [h * 1e9 / clock for h in hd]
        out[f"{name} set-up / T"] = [x / T for x in st]
    return f"CLKDIV {mi.CLKDIV} (BCLK {clock / T / 1e6:.4f} MHz); 64-word DMA ring", out


_i2s = []
for _n in ("tHC / T", "tLC / T"):
    _i2s.append(Limit(_n, 0.35, None, "x", "I2S", "Table 1, master mode (note 2a)"))
for _p in ("SD", "WS"):
    _i2s += [Limit(f"{_p} delay tdtr / T", None, 0.8, "x", "I2S", "Table 1, transmitter (note 4)"),
             Limit(f"{_p} hold thtr", 0, None, "ns", "I2S", "Table 1, transmitter (note 3)"),
             Limit(f"{_p} set-up / T", 0.2, None, "x", "I2S", "Table 1, receiver set-up tsr (note 5)")]
case("i2s", "i2s", "48.8 kHz stereo", _i2s)(i2s_measure)


# =====================================================================================
# HDLC (hdlc_tx)
# =====================================================================================

protocol("hdlc", "HDLC synchronous framing transmitter", "RFC1662",
         notes="ISO 13239 is not public; RFC 1662 section 5 gives the same bit-synchronous rules. "
               "The bits are read from DATA at each rising CLK edge.")


def hdlc_measure(clock):
    from .more import hdlc as mh

    async def scen(b):
        await b.setup(0, program("hdlc_tx"), 0, mh.tx_cfg())
        await b.start(1)
        await mh._tx_frames(b, mh.TX_FRAMES)
        await b.run(40 * mh.SIM_BIT)
    s = cached("hdlc_tx", scen)
    ce = [i for i, v in edges(s, mh.CLK) if v == 1]
    bits = [(s[i - 1] >> mh.DATA) & 1 for i in ce]      # level just before the rising edge
    # find flags; inside frames (between two flags that are not adjacent) the longest run of 1s
    flags, i = [], 0
    while i + 8 <= len(bits):
        if bits[i:i + 8] == mh.FLAG_BITS:
            flags.append(i)
            i += 8
        else:
            i += 1
    longest, frames = [], 0
    for a, b_ in zip(flags, flags[1:]):
        body = bits[a + 8:b_]
        if not body:
            continue
        frames += 1
        run = m = 0
        for x in body:
            run = run + 1 if x else 0
            m = max(m, run)
        longest.append(m)
    st, hd = setup_hold(s, mh.CLK, mh.DATA, active=1)
    return (f"CLKDIV {mh.SIM_DIV} ({clock / mh.SIM_BIT / 1e6:.3f} Mbit/s); 5 frames forcing stuffing",
            {"1s in a row inside a frame": longest, "frames between flags": [frames]})


case("hdlc", "hdlc_tx", "2.5 Mbit/s", [
    Limit("1s in a row inside a frame", None, 5, "bits", "RFC1662", "5.2 Transparency (bit stuffing)"),
    Limit("frames between flags", 5, 5, "count", "RFC1662", "5.1 Flag Sequence (0x7E opens and closes)"),
])(hdlc_measure)


# =====================================================================================
# JTAG (jtag) and SWD (swd)
# =====================================================================================

protocol("jtag", "JTAG (IEEE 1149.1) probe", "SSYA002",
         notes="IEEE 1149.1 is not public. TI's primer states the edge rules (TMS and TDI "
               "sampled on the rising edge of TCK, TDO changing on the falling edge); numeric "
               "set-up and hold times belong to each target part, so the check is that TMS and "
               "TDI never change at a rising edge, with the margin shown in ns.")


def jtag_measure(clock):
    from .more import jtag as mj
    s = cached("jtag", mj.jtag)
    out = {}
    for name, pin in (("TMS", mj.TMS), ("TDI", mj.TDI)):
        st, hd = setup_hold(s, mj.TCK, pin, active=1)
        out[f"{name} set-up to TCK rise"] = [x * 1e9 / clock for x in st]
        out[f"{name} hold after TCK rise"] = [x * 1e9 / clock for x in hd]
    hi, lo = high_low(s, mj.TCK, burst_gap=16 * (mj.CLKDIV + 1))
    out["TCK frequency"] = [clock / (h + l) / 1e6 for h, l in zip(hi, lo)]
    return f"CLKDIV {mj.CLKDIV} (TCK {clock / (4 * (mj.CLKDIV + 1)) / 1e6:.2f} MHz); pemu.more.jtag scan", out


_jt = []
for _n in ("TMS", "TDI"):
    _jt += [Limit(f"{_n} set-up to TCK rise", 1e-3, None, "ns", "SSYA002",
                  "section 3 (TAP): TMS and TDI sampled on the rising edge of TCK", "> 0"),
            Limit(f"{_n} hold after TCK rise", 1e-3, None, "ns", "SSYA002",
                  "section 3 (TAP): TMS and TDI sampled on the rising edge of TCK", "> 0")]
case("jtag", "jtag", "6.25 MHz TCK", _jt)(jtag_measure)


protocol("swd", "ARM Serial Wire Debug host", "ADIv5",
         notes="ADIv5 gives no electrical timing; its protocol-level limits are checked on the "
               "wire: the line reset, and the idle clocks after each data phase. CLKDIV 1, the "
               "setting the program header gives for real parts (6.25 MHz).")


def swd_measure(clock):
    from . import scenarios_ext as ext
    from .periph_ext import SwdTarget
    from .swdhost import SwdHost

    async def scen(b):
        target = b.gpio(SwdTarget(ext.SWCLK, ext.SWDIO))
        cfg = EngineConfig(clkdiv=1, out_base=ext.SWDIO, set_base=ext.SWDIO, in_base=ext.SWDIO,
                           set_count=1, side_base=ext.SWCLK, out_right=True, in_right=True,
                           autopull=True, autopush=True)
        await b.setup(0, program("swd"), 0, cfg)
        await b.start(1)
        host = SwdHost(b)
        await host.line_reset()
        assert await host.dp_read(0x0) == SwdTarget.IDCODE
        await host.dp_write(0x4, 0x50000000)
        assert await host.dp_read(0x4) == 0xF0000000
        await host.dp_write(0x8, 0x00)
        await host.mem_write(0x20000000, 0xCAFEF00D)
        assert await host.mem_read(0x20000000) == 0xCAFEF00D
        assert not target.errors, target.errors
        await b.run(200)                             # the last idle cycles leave the FIFO
    s = cached("swd", scen)
    ce = [i for i, v in edges(s, ext.SWCLK) if v == 1]
    # each rising edge: (SWDIO level, host driving)
    seq = [((s[i - 1] >> ext.SWDIO) & 1, (s[i - 1] >> OE(ext.SWDIO)) & 1) for i in ce]
    resets, idles = [], []
    run = 0
    for v, h in seq:
        if v == 1 and h:
            run += 1
        else:
            if run >= 20:
                resets.append(run)
            run = 0
    # parse transfers: host request (start 1 ... park 1, 8 bits), trn, ack(3), data phase
    k = 0
    while k < len(seq):
        v, h = seq[k]
        if not (h and v == 1):
            k += 1
            continue
        if k + 8 <= len(seq) and all(x[1] for x in seq[k:k + 8]) and seq[k + 6][0] == 0 \
                and seq[k + 7][0] == 1 and not (k + 50 <= len(seq) and all(x == (1, 1) for x in seq[k:k + 50])):
            req = [x[0] for x in seq[k:k + 8]]
            rnw = req[2]
            ack = [x[0] for x in seq[k + 9:k + 12]]
            j = k + 12
            if ack == [1, 0, 0]:                     # OK
                if rnw:
                    j += 33 + 1                      # data + parity, turnaround
                else:
                    j += 1 + 33                      # turnaround, data + parity
                n = 0
                while j + n < len(seq) and seq[j + n] == (0, 1):
                    n += 1
                nxt = j + n < len(seq) and seq[j + n] == (1, 1)
                idles.append(n if not nxt or n >= 8 else n)
            k = j
        else:
            while k < len(seq) and seq[k] == (1, 1):
                k += 1
    return f"CLKDIV 1 (SWCLK {clock / 8e6:.2f} MHz); line reset, IDCODE, CTRL/STAT, SELECT, memory write/read", \
        {"line reset (SWDIO high)": resets, "idle cycles after data phase": idles}


case("swd", "swd", "SWCLK = clock / 8", [
    Limit("line reset (SWDIO high)", 50, None, "count", "ADIv5", "5.4.1 Connection and line reset sequence",
          "SWCLK cycles"),
    Limit("idle cycles after data phase", 8, None, "count", "ADIv5",
          "5.1.1 Operational requirement (>= 8 more rising edges, or start the next operation)",
          "SWCLK cycles with SWDIO low before the clock stops"),
])(swd_measure)


# =====================================================================================
# SPI (spi_master, spi_fast) against a W25Q128JV serial flash
# =====================================================================================

protocol("spi", "SPI controller, mode 0 (Motorola)", "W25Q128JV",
         notes="SPI has no official timing standard; the limits are the target part's. The "
               "W25Q128JV is the flash the SPI scenarios model. Times are whole clocks (20 ns "
               "at 50 MHz), so a set-up of one clock is the least the model can show; the "
               "flash needs 1-3 ns.")


def spi_measure(clock, prog):
    from . import scenarios as sc
    from .more import limits as ml
    if prog == "spi_master":
        s = cached("spi_master", sc.spi_master_fast_read)
        sck, mosi, label = sc.SCK, sc.MOSI, "CLKDIV 0 (SCK = clock / 4), 0x03 read of 8 bytes"
    else:
        s = cached("spi_fast", ml.spi_25mhz)
        sck, mosi, label = ml.SCK, ml.MOSI, "CLKDIV 0 (SCK = clock / 2)"
    per = clk_periods(s, sck)
    hi, lo = high_low(s, sck, burst_gap=8)
    st, hd = setup_hold(s, sck, mosi, active=1)
    ns = 1e9 / clock
    return label, {"SCK frequency (0x03 read)": [clock / p / 1e6 for p in per if p < 16],
                   "SCK frequency (other)": [clock / p / 1e6 for p in per if p < 16],
                   "tCLH": [h * ns for h in hi], "tCLL": [l * ns for l in lo],
                   "tDVCH (MOSI set-up)": [x * ns for x in st], "tCHDX (MOSI hold)": [x * ns for x in hd]}


_spi = [Limit("SCK frequency (0x03 read)", None, 50, "MHz", "W25Q128JV", "9.6 AC Electrical Characteristics (fR)"),
        Limit("SCK frequency (other)", None, 104, "MHz", "W25Q128JV",
              "9.6 AC Electrical Characteristics (FR, 2.7-3.0 V)"),
        Limit("tCLH", 0.45 * 1e3 / 104, None, "ns", "W25Q128JV",
              "9.6 AC Electrical Characteristics, note 1 (>= 45% of 1/FR)"),
        Limit("tCLL", 0.45 * 1e3 / 104, None, "ns", "W25Q128JV",
              "9.6 AC Electrical Characteristics, note 1 (>= 45% of 1/FR)"),
        Limit("tDVCH (MOSI set-up)", 1, None, "ns", "W25Q128JV", "9.6 AC Electrical Characteristics"),
        Limit("tCHDX (MOSI hold)", 2, None, "ns", "W25Q128JV", "9.6 AC Electrical Characteristics")]
case("spi", "spi_master", "SCK = clock / 4", _spi)(lambda clock: spi_measure(clock, "spi_master"))
case("spi", "spi_fast", "SCK = clock / 2", _spi)(lambda clock: spi_measure(clock, "spi_fast"))


# =====================================================================================
# SPI modes 1-3 (sw/programs/added: spi_master_mode1/2/3) against the same flash
# =====================================================================================

protocol("spi_modes", "SPI controller, modes 1 to 3 (added programs)", "W25Q128JV",
         notes="Programs in sw/programs/added, written after the counted runs (not among the 72 "
               "shipped programs). The W25Q128JV supports modes 0 and 3 only, so its limits are "
               "the part's for mode 3; for modes 1 and 2 the same numbers are applied to the "
               "edge that samples MOSI (the falling edge in mode 1 and 2, the rising edge in "
               "mode 3), as a stand-in for a part in that mode. Times are whole clocks.")


def spi_mode_measure(clock, mode):
    from . import scenarios_brief as sb

    async def scen(b):
        got, dev, _ = await sb.spi_mode_run(b, mode, 0)
        assert got == sb.REPLY and dev.received == sb.SENT
    s = cached(f"spi_mode{mode}", scen)
    # Only while CS is low, where the device listens: enabling the outputs
    # moves SCK and MOSI together before CS falls (CPOL 0)
    cs = [i for i, v in edges(s, sb.CS)]
    s = s[cs[0]:cs[1] + 1]
    cpol, cpha = mode >> 1, mode & 1
    sample_rising = (cpol == 0) != (cpha == 1)
    per = clk_periods(s, sb.SCK)
    hi, lo = high_low(s, sb.SCK, burst_gap=8)
    st, hd = setup_hold(s, sb.SCK, sb.MOSI, active=int(sample_rising))
    ns = 1e9 / clock
    return ("CLKDIV 0 (SCK = clock / 4), 8 bytes each way",
            {"SCK frequency (0x03 read)": [clock / p / 1e6 for p in per if p < 16],
             "SCK frequency (other)": [clock / p / 1e6 for p in per if p < 16],
             "tCLH": [h * ns for h in hi], "tCLL": [l * ns for l in lo],
             "tDVCH (MOSI set-up)": [x * ns for x in st], "tCHDX (MOSI hold)": [x * ns for x in hd]})


for _m in (1, 2, 3):
    case("spi_modes", f"spi_master_mode{_m}", f"mode {_m}, SCK = clock / 4", _spi)(
        lambda clock, m=_m: spi_mode_measure(clock, m))


# =====================================================================================
# I2C target (sw/programs/added/i2c_target): the chip's own SDA edges
# =====================================================================================

protocol("i2c_target", "I2C target (added program)", "UM10204",
         notes="Program in sw/programs/added, written after the counted runs (not among the 72 "
               "shipped programs). A target drives only SDA (ACK bits and read data), so only "
               "its SDA edges are measured; SCL comes from a controller model "
               "(pemu.scenarios_brief.I2cController) run at the specification's minimum tLOW "
               "(4.7 us, 1.3 us), the worst case for set-up. tVD;ACK is the time from SCL "
               "falling to the chip's SDA change at the start of each acknowledge bit; tVD;DAT "
               "the same for the other bits. The 300 ns row is the internal SDA hold UM10204 "
               "asks of every device, which the program gives with a delay.")


def _i2c_target_limits(mode):
    sm = mode == "Sm"
    T = "Table 11"
    return [
        Limit("tHD;DAT", 0, None, "us", "UM10204", T + " (I2C-bus devices)"),
        Limit("internal SDA hold", 300, None, "ns", "UM10204",
              T + ", table notes (a device must internally provide a hold time of at least 300 ns)"),
        Limit("tVD;DAT", None, 3.45 if sm else 0.9, "us", "UM10204", T),
        Limit("tVD;ACK", None, 3.45 if sm else 0.9, "us", "UM10204", T),
        Limit("tSU;DAT", 250 if sm else 100, None, "ns", "UM10204", T),
        Limit("SDA changes while SCL is high", 0, 0, "count", "UM10204",
              "3.1.3 Data validity (SDA stable while SCL is HIGH)"),
    ]


def i2c_target_measure(s, sda, scl, clock):
    """The chip's SDA edges (its output enable changed) against SCL."""
    us = 1e6 / clock
    out = {"tHD;DAT": [], "internal SDA hold": [], "tVD;DAT": [], "tVD;ACK": [], "tSU;DAT": [],
           "SDA changes while SCL is high": [0]}
    last_fall, n_fall, pending = None, 0, None
    prev = s[0]
    for i in range(1, len(s)):
        v = s[i]
        if v == prev:
            continue
        d_scl = ((v ^ prev) >> scl) & 1
        d_sda = ((v ^ prev) >> sda) & 1
        scl_now, sda_now = (v >> scl) & 1, (v >> sda) & 1
        chip = ((v ^ prev) >> OE(sda)) & 1
        if d_sda and scl_now and not d_scl:
            if chip:
                out["SDA changes while SCL is high"][0] += 1
            elif sda_now == 0:
                n_fall = -1                      # a START: the next fall ends it
        if d_scl and scl_now and pending is not None:
            out["tSU;DAT"].append((i - pending) * 1e9 / clock)
            pending = None
        if d_scl and not scl_now:
            last_fall = i
            n_fall += 1
            pending = None
        if chip and d_sda and not scl_now and last_fall is not None:
            t = (i - last_fall) * us
            out["tHD;DAT"].append(t)
            out["internal SDA hold"].append(t * 1e3)
            out["tVD;ACK" if n_fall % 9 == 8 else "tVD;DAT"].append(t)
            pending = i
        prev = v
    return out


def i2c_target_run(clock, mode):
    from . import scenarios_brief as sb
    low_us, high_us = (4.7, 5.3) if mode == "Sm" else (1.3, 1.2)
    low, high = round(low_us * clock / 1e6), round(high_us * clock / 1e6)

    async def scen(b):
        sb.I2C_RATES["audit"] = (low, high)
        try:
            ctl, got, _ = await sb.i2c_target_run(b, "audit")
        finally:
            del sb.I2C_RATES["audit"]
        assert [r["acks"] for r in ctl.results] == [[True] * 5, [True] * 3, [False], [True]], ctl.results
    s = record(scen, clock)
    return (f"CLKDIV 0; controller SCL low {low_us} us, high {high_us} us",
            i2c_target_measure(s, sb.SDA, sb.SCL, clock))


for _mode in ("Sm", "Fm"):
    case("i2c_target", "i2c_target", f"{'Standard-mode 100 kHz' if _mode == 'Sm' else 'Fast-mode 400 kHz'}",
         _i2c_target_limits(_mode))(lambda clock, m=_mode: i2c_target_run(clock, m))


# =====================================================================================
# Receivers: DMX512 (dmx_rx), NEC infrared (nec_ir), USB full speed (usb_fs_rx)
# =====================================================================================

class Segments:
    """A ui_in device playing (level, seconds) segments at a given clock."""

    def __init__(self, segs, clock, idle=1):
        self.edges, t = [], 0.0
        for level, dur in segs:
            self.edges.append((round(t * clock), level))
            t += dur
        self.end = round(t * clock)
        self.idle, self.t, self.k, self.level = idle, 0, 0, idle

    def step(self, wires):
        while self.k < len(self.edges) and self.edges[self.k][0] <= self.t:
            self.level = self.edges[self.k][1]
            self.k += 1
        self.t += 1
        return self.level if self.t <= self.end else self.idle

    @property
    def done(self):
        return self.t > self.end


protocol("dmx", "DMX512 receiver (fixture)", "E1.11",
         notes="dmx_rx only receives, so the receiver side of E1.11 is checked: the program "
               "must decode packets sent with the shortest break and mark-after-break a "
               "receiver must accept (Table 7) and with the slowest and fastest bit times. "
               "A value of 1 means the fixture's 4 channels were all received as sent.")


def dmx_case(clock, brk_us, mab_us, bit_us):
    from .scenarios_ext import DMX_PIN
    div = div_rate(clock, 8, 250e3)
    frames = [[0] + [(17 * k + 3) & 255 for k in range(1, 12)],
              [0] + [(255 - 9 * k) & 255 for k in range(1, 12)]]
    segs = [(1, 40e-6)]
    for f in frames:
        segs += [(0, brk_us * 1e-6), (1, mab_us * 1e-6)]
        for v in f:
            for bt in [0] + [(v >> i) & 1 for i in range(8)] + [1, 1]:
                segs.append((bt, bit_us * 1e-6))
        segs.append((1, 20e-6))
    got = {}

    async def scen(b):
        cfg = EngineConfig(clkdiv=div, in_base=DMX_PIN, jmp_pin=DMX_PIN, in_right=True,
                           timeout=100, crc_init=4)
        await b.setup(0, program("dmx_rx"), 0, cfg)
        await b.push(0, 5)
        await b.dma(0, 0, 8, rx=True)
        await b.start(1)
        src = b.ui(Segments(segs, clock), DMX_PIN - 8)
        await b.run_until(lambda: src.done, limit=src.end + 10)
        await b.run(400)
        got["v"] = [w >> 8 for w in await b.ram_read(0, 8)]
    record(scen, clock)
    want = frames[0][5:9] + frames[1][5:9]
    return div, int(got["v"] == want)


def dmx_measure(clock):
    out = {}
    div = None
    for name, args in (("88 us break, 8 us MAB, 4.00 us bits", (88, 8, 4.0)),
                       ("bit time 3.92 us", (88, 8, 3.92)),
                       ("bit time 4.08 us", (88, 8, 4.08))):
        div, ok = dmx_case(clock, *args)
        out[name] = [ok]
    return f"CLKDIV {div} (8 ticks a bit); start address 5, 4 channels, 2 packets", out


case("dmx", "dmx_rx", "250 kbit/s", [
    Limit("88 us break, 8 us MAB, 4.00 us bits", 1, 1, "count", "E1.11",
          "8.3, 8.4 and Table 7 (receiver: BREAK >= 88 us, MAB >= 8 us)"),
    Limit("bit time 3.92 us", 1, 1, "count", "E1.11", "Table 7 (bit time 3.92-4.08 us)"),
    Limit("bit time 4.08 us", 1, 1, "count", "E1.11", "Table 7 (bit time 3.92-4.08 us)"),
])(dmx_measure)


protocol("nec", "NEC infrared receiver", "VISHAY-IR",
         notes="The NEC format has no public specification with tolerances; Vishay's application "
               "note gives the nominal format (9 ms leader burst, 4.5 ms space, 560 us bursts, "
               "1.125 / 2.25 ms bit periods). The check is that nec_ir decodes a frame and a "
               "repeat sent exactly to those values at the real CLKDIV. Run at 50 MHz only "
               "(each frame is 3.4 million clocks).")


def nec_measure(clock):
    from .periph_ext import NecRemote
    from .scenarios_ext import IR_PIN
    unit = 562.5e-6 * clock
    div = div_rate(clock, 8, 1 / 562.5e-6)
    got = []

    async def scen(b):
        remote = b.ui(NecRemote(unit, [("frame", 0x04, 0x08), ("repeat",)], gap=8, lead=1),
                      IR_PIN - 8)
        cfg = EngineConfig(clkdiv=div, in_base=IR_PIN, jmp_pin=IR_PIN, in_right=True,
                           autopush=True, timeout=80)
        await b.setup(0, program("nec_ir"), 0, cfg)
        await b.start(1)
        await b.run_until(lambda: remote.done, limit=int(200 * unit))
        n = ((await b.status(0)) >> 8) & 7         # RX FIFO level (STATUS[10:8])
        for _ in range(n):
            got.append(await b.pop(0))
    record(scen, clock)
    pairs = list(zip(got[::2], got[1::2]))
    dec = [("repeat",) if w1 == 0 else ("frame", w0 & 0xFF, w1 & 0xFF) for w0, w1 in pairs]
    return (f"CLKDIV {div} (8 ticks a 562.5 us unit)",
            {"frames decoded (nominal timing)": [int(dec[:1] == [("frame", 0x04, 0x08)])],
             "repeat codes decoded": [int(dec[1:2] == [("repeat",)])]})


case("nec", "nec_ir", "38 kHz NEC", [
    Limit("frames decoded (nominal timing)", 1, 1, "count", "VISHAY-IR", "'The NEC Code' (Fig. 5)"),
    Limit("repeat codes decoded", 1, 1, "count", "VISHAY-IR", "'The NEC Code' (leader and a single bit)"),
], clocks=(50e6,))(nec_measure)


protocol("usbfs", "USB full-speed receiver", "USB20",
         notes="usb_fs_rx only receives. USB 2.0 requires a full-speed transmitter's rate to be "
               "12 Mb/s +-0.25%; the receiver must decode packets at both ends of that range. "
               "The model's source (pemu.periph_line.UsbFsSource) adds 4 ns of edge jitter. "
               "Written for 50 MHz only (BITINC 15729).")


def usbfs_measure(clock):
    from . import scenarios  # noqa: F401  (scenarios imports scenarios_v5 at its end)
    from . import scenarios_v5 as v5
    out = {}
    for name, fn in (("packets decoded at +2500 ppm", v5.usb_fs_rx),
                     ("packets decoded at -2500 ppm", v5.usb_fs_rx_slow)):
        try:
            record(fn, clock)
            out[name] = [1]
        except AssertionError:
            out[name] = [0]
    return "LINECFG NRZI, stuffing, SE0; BITINC 15729", out


case("usbfs", "usb_fs_rx", "12 Mbit/s", [
    Limit("packets decoded at +2500 ppm", 1, 1, "count", "USB20", "7.1.11 and Table 7-9 (TFDRATE 11.97-12.03 Mb/s)"),
    Limit("packets decoded at -2500 ppm", 1, 1, "count", "USB20", "7.1.11 and Table 7-9 (TFDRATE 11.97-12.03 Mb/s)"),
], clocks=(50e6,))(usbfs_measure)


# =====================================================================================
# 10BASE-T (eth_tx)
# =====================================================================================

protocol("eth", "10BASE-T transmitter", "UNH-MAU",
         notes="IEEE 802.3 is not public; the UNH-IOL test suite restates the link-integrity "
               "timing with its clause 14 subclause. The TP_IDL and link-pulse waveform "
               "templates (Figures 14-10 and 14-12) are analogue templates and need the board; "
               "they are listed as unsourced here. Needs exactly 50 MHz (5 clocks a bit), so "
               "it is not run at 66 MHz.")


class LinePair:
    """Half-clock monitor of a differential pair: +1, -1 or 0 per 10 ns at 50 MHz."""
    half_clock = True

    def __init__(self, p, n):
        self.p, self.n, self.s = p, n, []

    def _st(self, w):
        a, b = (w >> self.p) & 1, (w >> self.n) & 1
        return 0 if a == b else (1 if a else -1)

    def step2(self, first, second):
        self.s.append(self._st(first))
        self.s.append(self._st(second))
        return 0

    def step(self, wires):
        return self.step2(wires, wires)


def eth_measure(clock):
    from . import scenarios as sc
    mon = {}

    async def scen(b):
        m = b.monitor(LinePair(sc.ETH_TD, sc.ETH_TD + 1))
        mon["m"] = m
        await b.setup(0, program("eth_tx"), 0, sc.eth_tx_cfg())
        await b.start(1)
        await b.run(int(17e-3 * clock))
        await sc.eth_send(b, sc.eth_hello(1))
        await b.run(int(40e-3 * clock))
    record(scen, clock)
    s = mon["m"].s                       # half clocks
    hc = 0.5 / clock
    bursts, start, cur = [], None, 0
    for i, x in enumerate(s):
        if x != 0 and start is None:
            start = i
        if x == 0 and start is not None:
            bursts.append((start, i))
            start = None
    nlp = [(a, b) for a, b in bursts if (b - a) * hc < 300e-9]
    frames = [(a, b) for a, b in bursts if (b - a) * hc >= 300e-9]
    out = {"link test pulse interval": [], "TP_IDL to first link test pulse": []}
    for (a1, _), (a2, _) in zip(nlp, nlp[1:]):
        if not any(a1 < fa < a2 for fa, _ in frames):
            out["link test pulse interval"].append((a2 - a1) * hc * 1e3)
    for fa, fb in frames:
        nxt = [a for a, _ in nlp if a > fb]
        if nxt:
            out["TP_IDL to first link test pulse"].append((nxt[0] - fb) * hc * 1e3)
    return "CLKDIV 0, link pulse divider 11, TIMEOUT 0xFFFF (sc.eth_tx_cfg defaults); one UDP frame", out


case("eth", "eth_tx", "10 Mbit/s", [
    Limit("link test pulse interval", 8, 24, "ms", "UNH-MAU", "Test 14.1.1 (IEEE 802.3 14.2.1.1: 16 ms +-8 ms)"),
    Limit("TP_IDL to first link test pulse", 8, 24, "ms", "UNH-MAU",
          "Test 14.1.1 (IEEE 802.3 14.2.1.1: 16 ms +-8 ms)"),
], clocks=(50e6,))(eth_measure)


# =====================================================================================
# proposed program fixes (sw/programs/proposed): same measurements
# =====================================================================================

for _mode in ("Sm", "Fm"):
    case("i2c", "i2c_master", f"{'Standard-mode 100 kHz' if _mode == 'Sm' else 'Fast-mode 400 kHz'}",
         _i2c_limits(_mode), proposed=True)(
        lambda clock, m=_mode: i2c_run(clock, m, "i2c_master", True, ticks=11))
case("modbus", "uart_tx_8n2", "frame by DMA (no host pacing)", _modbus_limits, proposed=True)(
    lambda clock: modbus_measure(clock, False, "uart_tx_8n2", True))


# =====================================================================================
# limits that could not be sourced (not checked)
# =====================================================================================

UNSOURCED = [
    ("PS/2 (ps2_host)", "host request-to-send: clock held low >= 100 us, data low, clock released; "
     "device clock 10-16.7 kHz", "IBM's PS/2 Hardware Interface Technical Reference is only a "
     "scanned image we could not read; secondary pages and patents are not the specification"),
    ("CEC", "bit timings of HDMI-CEC", "no shipped CEC program; HDMI 1.4 CEC is not public"),
    ("10BASE-T (eth_tx)", "TP_IDL template (Figure 14-10), link test pulse template (Figure 14-12), "
     "10 Mb/s +-0.01%", "IEEE 802.3 clause 14 is not public; the UNH-IOL suite names the templates "
     "but does not restate them"),
    ("NEC IR (nec_ir)", "acceptance tolerance on the leader and bit times",
     "no public NEC specification gives tolerances"),
    ("JTAG (jtag)", "numeric TCK frequency, TMS/TDI set-up and hold", "IEEE 1149.1 is not public; "
     "numbers are per target part"),
    ("SWD (swd)", "numeric SWCLK frequency and SWDIO set-up/hold", "ADIv5 gives none; per target part"),
    ("SPI (spi_master)", "MISO tCLQV (6 ns) against the program's sample point",
     "sampled 4 * (CLKDIV + 1) - 2 clocks after the falling edge (program header); not an edge "
     "on the pins, so not measured here"),
]


# =====================================================================================
# findings the audit is expected to report (docs/spec-audit.md)
# =====================================================================================

# Programs changed because of this audit (firmware only), with the values the
# audit measured on the programs before the change (origin/main 05cb9175).
FIXED = [
    # (protocol, program, setting, clock MHz, parameter, limit, before, after-row key, change)
    ("ws2812", "ws2812", "WS2812B V5 limits", 50, "T1L", "480 ns",
     "a 1 bit's low tail one tick longer: 6 high + 5 low (was 6 + 4); a 0 unchanged"),
    ("ws2812", "ws2812", "WS2812B V5 limits", 66, "T1L", "484.8 ns",
     "the same change"),
    ("ws2812", "ws2812_bridge", "WS2812B V5 limits", 50, "T1L", "480 ns",
     "the same change in the bridge's bit loop"),
]

KNOWN = {
    # (protocol, program, setting, clock MHz, parameter)
    ("ws2812", "ws2812", "earlier WS2812B limits", 66, "T1L"),
    ("modbus", "uart_tx", "frame by DMA (no host pacing)", 50, "stop bits (no parity)"),
    ("modbus", "uart_tx", "frame by DMA (no host pacing)", 66, "stop bits (no parity)"),
    ("i2c", "i2c_master", "Fast-mode 400 kHz", 66, "tLOW"),
    ("can", "can_tx", "1 Mbit/s", 66, "bit rate error"),
    ("can", "can_tx", "500 kbit/s", 66, "bit rate error"),
    ("usb", "usb_ls_tx", "1.5 Mbit/s", 66, "data rate"),
}

SEVERITY = {
    ("ws2812", "T1L"): ("low", "66 MHz only, and only against the earlier WS2812B table: "
                        "after the fix a 1 bit's low is 5 ticks, 600 ns at 50 MHz (the top of "
                        "that table's 300-600 ns) and 606 ns at 66 MHz (8-clock ticks). The "
                        "current WS2812B V5 table (580-1000 ns) is met at both clocks. No tick "
                        "length at 66 MHz meets both tables with this bit shape."),
    ("modbus", "stop bits (no parity)"): ("low", "uart_tx makes 8N1 characters, so a Modbus RTU "
                                          "frame fed by DMA has 1 stop bit where Modbus needs 2 "
                                          "(no parity). The stacked check passes only because the "
                                          "host spaces the characters 11 bits apart. Most receivers "
                                          "check only the first stop bit."),
    ("i2c", "tLOW"): ("low", "66 MHz only: by the header's rule (a bit >= 10 ticks) Fast-mode gets "
                      "CLKDIV 16, so SCL low is 5 ticks = 1.288 us < 1.3 us. CLKDIV 17 or the "
                      "proposed program fixes it. At 50 MHz Fast-mode tLOW is exactly 1.3 us (no "
                      "margin)."),
    ("can", "bit rate error"): ("low", "66 MHz only: a 25-tick bit gives 1 Mbit/s and 500 kbit/s "
                                "only at clocks that are multiples of 25 MHz; at 66 MHz the nearest "
                                "CLKDIV is 12% / 5.6% off. 125 kbit/s works (+0.6%). Not a 50 MHz "
                                "problem."),
    ("usb", "data rate"): ("low", "66 MHz only: USB low speed needs 1.5 Mbit/s +-1.5%; with 3 "
                           "ticks a bit no CLKDIV is inside the window at 66 MHz. Not a 50 MHz "
                           "problem."),
}


# =====================================================================================
# running, reporting
# =====================================================================================

def run_all(only=None, clocks=None, proposed=False, log=None):
    rows = []
    for key, p in PROTOCOLS.items():
        if only and key not in only:
            continue
        for c in p["cases"]:
            if c.proposed != proposed and proposed != "both":
                continue
            for clk in c.clocks:
                if clocks and clk not in clocks:
                    continue
                cfg, m = c.run(clk)
                for lim in c.limits:
                    rows.append(Row(key, clk, c.program, cfg, lim, list(m.get(lim.param, [])),
                                    ).judge())
                    rows[-1].setting = c.setting
                    rows[-1].proposed = c.proposed
                if log:
                    bad = [r for r in rows[-len(c.limits):] if r.ok is False]
                    log(f"{key:8s} {c.program:14s} {c.setting:34s} {clk / 1e6:3.0f} MHz: "
                        f"{len(c.limits) - len(bad)}/{len(c.limits)} within"
                        + (f" -- OUT: {', '.join(r.limit.param for r in bad)}" if bad else ""))
    return rows


def violations(rows):
    return {(r.proto, r.program, r.setting, round(r.clock / 1e6), r.limit.param)
            for r in rows if r.ok is False and not r.proposed}


def fmt(x, unit):
    if x is None:
        return "-"
    if unit in ("count", "TQ"):
        return f"{x:g}"
    a = abs(x)
    if a >= 100:
        return f"{x:.1f}"
    if a >= 10:
        return f"{x:.2f}"
    return f"{x:.3g}" if a >= 0.01 or a == 0 else f"{x:.2g}"


def limit_text(l):
    u = "" if l.unit in ("count", "x") else " " + l.unit
    if l.lo is not None and l.hi is not None:
        return f"{fmt(l.lo, l.unit)}" + (f"" if l.lo == l.hi else f" to {fmt(l.hi, l.unit)}") + u
    if l.lo is not None:
        return (">= " if l.lo > 1e-2 or l.lo == 0 else "> ") + fmt(0 if l.lo < 1e-2 else l.lo, l.unit) + u
    return "<= " + fmt(l.hi, l.unit) + u


def to_json(rows):
    return [{"protocol": r.proto, "program": r.program, "setting": r.setting,
             "clock_mhz": r.clock / 1e6, "config": r.config, "parameter": r.limit.param,
             "min": r.limit.lo, "max": r.limit.hi, "unit": r.limit.unit,
             "doc": DOCS[r.limit.doc], "where": r.limit.where, "n": r.n, "worst": r.worst,
             "margin": r.margin, "ok": r.ok, "proposed": r.proposed} for r in rows]


def summary(rows, clock=None):
    rs = [r for r in rows if not r.proposed and (clock is None or r.clock == clock) and r.ok is not None]
    ok = sum(1 for r in rs if r.ok)
    return ok, len(rs), len({r.proto for r in rs})


def write_doc(rows, path, proposed_rows=()):
    L = []
    w = L.append
    ok50, n50, k50 = summary(rows, 50e6)
    ok66, n66, k66 = summary(rows, 66e6)
    okall, nall, kall = summary(rows)
    w("# Spec audit: shipped programs against official limits\n")
    w("Generated by `python3 -m pemu.spec_audit --doc ../docs/spec-audit.md` (run in `sw/`) from "
      "[`sw/pemu/spec_audit.py`](../sw/pemu/spec_audit.py). Do not edit by hand.\n")
    w("sigrok's decoders are lenient: they decode a bit that is 20% short or an I2C START held "
      "half as long as the bus specification asks. This audit runs each shipped program on the "
      "Python model (`sw/pemu/model.py`) at 50 MHz, the clock the firmware is written for, and at "
      "66 MHz, the clock the layout passes the template STA at, measures every limited parameter from the "
      "pin edges, and compares it with a limit read from the protocol's specification or the "
      "target part's datasheet. Each limit names its document and section or table.\n")
    w(f"**Summary: {ok50} of {n50} parameters within spec across {k50} protocols at 50 MHz; "
      f"{ok66} of {n66} at 66 MHz ({k66} protocols run there); {okall} of {nall} in all.**\n")
    viol = [r for r in rows if r.ok is False and not r.proposed]
    w("## Violations\n")
    if not viol:
        w("None.\n")
    else:
        w("| Protocol | Program | Setting | Clock | Parameter | Limit | Measured worst | Severity |")
        w("|---|---|---|---|---|---|---|---|")
        for r in viol:
            sev = SEVERITY.get((r.proto, r.limit.param), ("?", ""))[0]
            w(f"| {PROTOCOLS[r.proto]['title']} | `{r.program}` | {r.setting} | {r.clock / 1e6:.0f} MHz | "
              f"{r.limit.param} | {limit_text(r.limit)} | {fmt(r.worst, r.limit.unit)} | {sev} |")
        w("")
        seen = set()
        for r in viol:
            k = (r.proto, r.limit.param)
            if k in seen or k not in SEVERITY:
                continue
            seen.add(k)
            w(f"- **{PROTOCOLS[r.proto]['title']}, {r.limit.param}** ({SEVERITY[k][0]}): {SEVERITY[k][1]}")
        w("")
    tight = [r for r in rows if r.ok and not r.proposed and r.margin is not None and abs(r.margin) < 1e-9
             and r.limit.unit not in ("count",) and r.limit.lo != r.limit.hi]
    if tight:
        w("## At the limit (zero margin on the ideal pins)\n")
        w("These pass on the model, where pins switch instantly. On a board the rise and fall "
          "times come off the margin, so they are the parameters to measure first.\n")
        w("| Protocol | Program | Setting | Clock | Parameter | Limit | Measured |")
        w("|---|---|---|---|---|---|---|")
        for r in tight:
            w(f"| {PROTOCOLS[r.proto]['title']} | `{r.program}` | {r.setting} | {r.clock / 1e6:.0f} MHz | "
              f"{r.limit.param} | {limit_text(r.limit)} | {fmt(r.worst, r.limit.unit)} |")
        w("")
    w("## Programs changed by this audit\n")
    w("These shipped programs broke a cited limit and were changed (firmware only; the chip is "
      "unchanged). Before: measured by this tool on the programs as they were at commit "
      "05cb9175. After: measured on the programs as they are now (rows below). Each changed "
      "program also passes sigrok's decoder (`sw/tests/test_spec_audit.py`, "
      "`pemu.independent`) and the existing model tests.\n")
    w("| Protocol | Program | Setting | Clock | Parameter | Limit | Before | After | Change |")
    w("|---|---|---|---|---|---|---|---|---|")
    for proto, prog, setting, mhz, param, before, change in FIXED:
        after = [r for r in rows if (r.proto, r.program, r.setting, round(r.clock / 1e6),
                                     r.limit.param) == (proto, prog, setting, mhz, param)
                 and not r.proposed]
        a_txt = fmt(after[0].worst, after[0].limit.unit) + " " + after[0].limit.unit if after else "not run"
        lim = limit_text(after[0].limit) if after else "-"
        w(f"| {PROTOCOLS[proto]['title']} | `{prog}` | {setting} | {mhz} MHz | {param} | {lim} | "
          f"{before} | {a_txt} | {change} |")
    w("")
    if proposed_rows:
        w("## Proposed program fixes (firmware; for review, not applied)\n")
        w("Each proposed program is in `sw/programs/proposed/`; the shipped programs these would replace are unchanged. "
          "The rows below are the same measurements on the proposed program; "
          "`sw/tests/test_spec_audit.py` also runs sigrok's decoder on each one.\n")
        w("| Protocol | Proposed program | Setting | Clock | Parameter | Limit | Measured worst | Margin | Result |")
        w("|---|---|---|---|---|---|---|---|---|")
        for r in proposed_rows:
            w(f"| {PROTOCOLS[r.proto]['title']} | `proposed/{r.program}` | {r.setting} | {r.clock / 1e6:.0f} MHz | "
              f"{r.limit.param} | {limit_text(r.limit)} | {fmt(r.worst, r.limit.unit)} | "
              f"{fmt(r.margin, r.limit.unit)} | {'within' if r.ok else 'OUT' if r.ok is False else 'n/a'} |")
        w("")
    w("## How it measures\n")
    w(__doc__.split("How a parameter is measured.")[1].strip().replace("\n\n", "\n\n") + "\n")
    w("## Per protocol\n")
    for key, p in PROTOCOLS.items():
        rs = [r for r in rows if r.proto == key and not r.proposed]
        if not rs:
            continue
        w(f"### {p['title']}\n")
        w(f"Specification: {DOCS[p['spec']]}.\n")
        if p["notes"]:
            w(p["notes"] + "\n")
        configs = []
        for r in rs:
            c = (r.program, r.setting, r.clock, r.config)
            if c not in configs:
                configs.append(c)
        for prog, setting, clk, cfg in configs:
            w(f"- `{prog}`, {setting}, {clk / 1e6:.0f} MHz: {cfg}")
        w("")
        w("| Program | Setting | Clock | Parameter | Limit | Measured worst (n) | Margin | Result | Spec |")
        w("|---|---|---|---|---|---|---|---|---|")
        for r in rs:
            res = "within" if r.ok else ("**OUT**" if r.ok is False else "not measured")
            w(f"| `{r.program}` | {r.setting} | {r.clock / 1e6:.0f} MHz | {r.limit.param} | "
              f"{limit_text(r.limit)} | {fmt(r.worst, r.limit.unit)} ({r.n}) | "
              f"{fmt(r.margin, r.limit.unit)} | {res} | {r.limit.doc}, {r.limit.where} |")
        w("")
    w("## Not checked: limits without a public source\n")
    w("| Protocol | Limit | Why not |")
    w("|---|---|---|")
    for proto, lim, why in UNSOURCED:
        w(f"| {proto} | {lim} | {why} |")
    w("")
    w("## Documents\n")
    used = sorted({r.limit.doc for r in rows})
    for d in used:
        w(f"- **{d}**: {DOCS[d]}")
    w("")
    with open(path, "w") as f:
        f.write("\n".join(L))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--only", nargs="*", help="protocol keys: " + " ".join(PROTOCOLS))
    ap.add_argument("--clock", type=float, nargs="*", help="clocks in MHz (default 50 66)")
    ap.add_argument("--doc", help="write the markdown report here")
    ap.add_argument("--json", help="write every row as JSON here")
    ap.add_argument("--proposed", action="store_true", help="also measure the proposed fixes")
    a = ap.parse_args(argv)
    clocks = [c * 1e6 for c in a.clock] if a.clock else None
    rows = run_all(a.only, clocks, False, log=print)
    prop = run_all(a.only, clocks, True, log=print) if a.proposed else []
    ok, n, k = summary(rows)
    print(f"\n{ok} of {n} parameters within spec across {k} protocols")
    for v in sorted(violations(rows)):
        print("  OUT:", v, "(known)" if v in KNOWN else "(NEW)")
    for r in prop:
        if r.ok is False:
            print("  proposed fix still OUT:", r.proto, r.program, r.setting, r.limit.param)
    if a.doc:
        write_doc(rows, a.doc, prop)
    if a.json:
        with open(a.json, "w") as f:
            json.dump(to_json(rows + prop), f, indent=1)
    got = violations(rows)
    expected = {v for v in KNOWN if (not a.only or v[0] in a.only)
                and (not clocks or v[3] * 1e6 in clocks)}
    new, gone = got - expected, expected - got
    bad_prop = [r for r in prop if r.ok is False]
    if new or gone or bad_prop:
        print("NEW violations:", sorted(new)) if new else None
        print("known violations no longer seen (update KNOWN):", sorted(gone)) if gone else None
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
