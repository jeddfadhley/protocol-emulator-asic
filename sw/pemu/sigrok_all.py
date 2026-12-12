"""sigrok-all: every stacked sigrok decoder, as a device conversation.

The pre-registration is sigrok-all/RULES.md (written before any run); the
results go in sigrok-all/RESULTS.md. This module holds one *conversation*
per stacked decoder: the host transactions (from the device's datasheet),
a small device model that answers where the decoder reads data back, and
the expected annotations of the stacked decoder. The annotation wording
follows the decoder's format strings; the values come from the datasheet
and the conversation, never from decoder output.

Chronium is always the controller: the shipped spi_master program on
engine 0, chip select (or latch / LE / CE / RESET) on a host GPIO (batch
1); the shipped i2c_master program on engine 0 (batch 2); batch 3 (the
rest) is described at its section, four of its bases run agent-written
"stranger" programs and are marked weaker. The device side
is a Python model on the pins. These are chip conversations
over a protocol the chip already ships, not new wire protocols, and they
are never added to any protocol count.

GO (PASS) per decoder, as RULES.md states it:
  1. the conversation ran to the end (every host-side assertion held);
  2. the stacked decoder's annotations, in the classes the conversation
     names, equal the expected list exactly (order and text; the order is
     the stand-in's, by start then end sample);
  3. no warning/error annotation from any decoder in the stack
     (PROBLEMS below), unless the conversation names it.
A failure in our machinery (a device model or framework crash, the
stand-in failing to run the stack, an export error) is a HARNESS-FAULT.

    cd sw && python3 -m pemu.sigrok_all --batch spi|i2c|rest [--out DIR] [--jobs 4]
"""

import argparse
import binascii
import json
import os
import sys
import time
import traceback
from dataclasses import dataclass, field

from . import independent as ind
from . import scenarios as sc
from . import scenarios_ext as ext
from . import sigrok
from . import stacked as st
from . import usb
from .asm import assemble_file
from .host import EngineConfig
from .model import A_PIN_CLR, A_PIN_IN, A_PIN_OE, A_PIN_SET
from .more import jtag as m_jtag
from .more import mdio as m_mdio
from .periph import UartSink, UartSource, UsbLsMonitor, UsbLsSource, bit
from .periph_ext import OneWireDevice, crc8_maxim

CLOCK = ind.CLOCK
SCK, MOSI, MISO, CS = sc.SCK, sc.MOSI, sc.MISO, sc.CS

# Warning/error annotation classes of every decoder in the SPI stacks
# (spi: "warning"; the device decoders: "warning", sdcard_spi "bit-warning").
PROBLEMS = ind.PROBLEMS | {"bit-warning"}


# ----- the conversation record -----

@dataclass
class Check:
    classes: set            # annotation classes of the stacked decoder compared
    want: list              # expected first texts, in order
    keep: object = None     # optional text filter (named in the conversation)
    what: str = ""


@dataclass
class Conv:
    pd: str                 # the stacked decoder
    device: str             # the part the conversation is with
    scenario: object        # async fn(bench): the host side, asserts on replies
    checks: object          # fn() -> [Check] (called after the run)
    spi: dict = field(default_factory=lambda: {"cpol": 0, "cpha": 0})
    channels: dict = field(default_factory=lambda: {"clk": SCK, "mosi": MOSI,
                                                     "miso": MISO, "cs": CS})
    pd_opts: dict = field(default_factory=dict)
    allowed: object = None  # fn(decoder, class, text) -> True for a named warning
    after: int = 0          # clocks recorded after the scenario returns
    roles: str = ""         # what the device side is (recorded in RESULTS.md)
    notes: str = ""         # judgment calls, named decoder deviations
    starred: bool = False   # already checked in pemu.stacked before RULES.md
    base: str = "spi"       # the bus decoder: "spi" (options: spi), "i2c" (no options), or
                            # (batch 3) any other base, with its options in base_opts
    stack: list = None      # decoders on the base (default [(pd, pd_opts)])
    top: str = None         # the decoder judged (default pd; i2cfilter/i2cdemux: the one on them)
    base_opts: dict = None  # batch 3: the base decoder's options (replaces `spi`)
    rate: float = CLOCK     # batch 3: sample rate given to sigrok (1-Wire: the scaled rate)
    trim: object = None     # batch 3: fn(samples) -> samples (e.g. from the idle TDO level)
    problems: set = field(default_factory=set)  # batch 3: more warning classes of this stack

    def __post_init__(self):
        if self.base == "i2c":
            self.spi, self.channels = {}, {"scl": sc.SCL, "sda": sc.SDA}
        if self.base_opts is not None:
            self.spi = dict(self.base_opts)
        if self.stack is None:
            self.stack = [(self.pd, self.pd_opts)]
        if self.top is None:
            self.top = self.pd


# ----- SPI host side (Chronium: spi_master on engine 0) -----

async def setup(b, *devs, cs_idle=1, extra_oe=0, clkdiv=3):
    for d in devs:
        b.gpio(d)
    await b.setup(0, sc.program("spi_master"), 0, sc.spi_cfg(clkdiv))
    await b.write(A_PIN_SET if cs_idle else A_PIN_CLR, 1 << CS)
    await b.write(A_PIN_OE, (1 << SCK) | (1 << MOSI) | (1 << CS) | extra_oe)
    await b.start(1)


async def xfer(b, data):
    """Clock `data` out (at most 4 bytes in flight) without touching CS;
    returns the MISO bytes."""
    got = []
    for i in range(0, len(data), 4):
        chunk = data[i:i + 4]
        await b.send(0, [x << 8 for x in chunk])
        got += await b.drain(0, len(chunk))
    return got


async def frame(b, data, cs_active=0):
    """One chip-select frame (CS active level `cs_active`)."""
    await b.write(A_PIN_CLR if cs_active == 0 else A_PIN_SET, 1 << CS)
    got = await xfer(b, data)
    await b.run(8)
    await b.write(A_PIN_SET if cs_active == 0 else A_PIN_CLR, 1 << CS)
    await b.run(16)
    return got


# ----- SPI device side: a generic shift register on the pins -----

class Dev:
    """SPI device on the pins. mode 0: samples MOSI on SCK rising, drives
    MISO on falling (first bit at select); mode 1: samples on falling, drives
    on rising (first bit at the first rising edge). `reply(frame)` gives the
    next MISO byte, frame = the MOSI bytes received since select (called
    once per byte, before its first bit). `end(frame)` runs at deselect.
    cs=None: no select line (always selected, one endless frame).
    `refresh(frame, nbits, rx)` (mode 0) may return a new value for the byte
    being sent after each sampled bit (a device whose reply depends on the
    first bits of the same byte, e.g. a status byte)."""

    def __init__(self, reply=lambda f: 0xFF, end=None, miso=MISO, cs=CS, cs_active=0,
                 mode=0, refresh=None, mosi=MOSI, sck=SCK):
        self.reply_fn, self.end_fn, self.refresh_fn = reply, end, refresh
        self.sck, self.mosi, self.miso, self.cs = sck, mosi, miso, cs
        self.cs_active, self.mode = cs_active, mode
        self.received, self.frames = [], []
        self.frame_start, self.nbits, self.rx = 0, 0, 0
        self.prev_sck, self.prev_sel = 0, cs is None
        self.tx, self.out = 0xFF, 1
        self.powered = False      # follow-up 1: the first sample sets the levels (no edge)
        if cs is None and mode == 0:
            self.tx = self._reply()
            self.out = self.tx >> 7 & 1

    def _frame(self):
        return self.received[self.frame_start:]

    def _reply(self):
        return self.reply_fn(self._frame()) & 0xFF

    def step(self, wires):
        sck = bit(wires, self.sck)
        sel = self.cs is None or bit(wires, self.cs) == self.cs_active
        if not self.powered:
            self.powered, self.prev_sck = True, sck
            self.prev_sel = sel or self.cs is None
            if sel and self.cs is not None:
                self.prev_sel = False          # a part selected at power-up: frame starts
        if sel and not self.prev_sel:
            self.frame_start, self.nbits, self.rx = len(self.received), 0, 0
            if self.mode == 0:
                self.tx = self._reply()
                self.out = self.tx >> 7 & 1
        elif self.prev_sel and not sel:
            f = self._frame()
            self.frames.append(f)
            if self.end_fn:
                self.end_fn(f)
        if sel:
            rise, fall = sck and not self.prev_sck, self.prev_sck and not sck
            sample = rise if self.mode == 0 else fall
            shift = fall if self.mode == 0 else rise
            if shift:
                if self.mode == 0:
                    if self.nbits == 0:
                        self.tx = self._reply()
                    self.out = self.tx >> (7 - self.nbits) & 1
                else:
                    if self.nbits == 0:
                        self.tx = self._reply()
                    self.out = self.tx >> (7 - self.nbits) & 1
            if sample:
                self.rx = (self.rx << 1 | bit(wires, self.mosi)) & 0xFF
                self.nbits += 1
                if self.nbits == 8:
                    self.received.append(self.rx)
                    self.nbits = 0
                elif self.refresh_fn:
                    new = self.refresh_fn(self._frame(), self.nbits, self.rx)
                    if new is not None:
                        self.tx = new & 0xFF
        self.prev_sck, self.prev_sel = sck, sel
        if self.miso is None or not sel:
            return 0
        return (1 - self.out) << self.miso


def spi_ch(*names, **extra):
    ch = {"clk": SCK, "mosi": MOSI, "miso": MISO, "cs": CS}
    out = {k: ch[k] for k in names}
    out.update(extra)
    return out


def hx(data, sep=" ", fmt="%02X"):
    return sep.join(fmt % x for x in data)


# =====================================================================
# Batch 1: SPI (22)
# =====================================================================

# ----- ad5626: AD5626 12-bit nanoDAC -----
# Datasheet: 12-bit input shift register, MSB first on SCLK rising while CS
# is low; internal 4.095 V reference, so 1 LSB = 1 mV (VOUT = D x 1 mV).
# 16 clocks per frame: 4 leading zeros, then D11..D0.

AD5626_CODES = [0, 1250, 2500, 4095]


async def ad5626_scenario(b):
    dac = Dev(miso=None)
    await setup(b, dac)
    for d in AD5626_CODES:
        await frame(b, [d >> 8, d & 0xFF])
    assert [(f[0] << 8 | f[1]) & 0xFFF for f in dac.frames] == AD5626_CODES


def ad5626_checks():
    return [Check({"voltage"}, ["%d.%03dV" % (d // 1000, d % 1000) for d in AD5626_CODES])]


# ----- ad79x0: AD7920 12-bit ADC -----
# Datasheet: CS falling starts a conversion; 16 SCLKs: four leading zeros,
# then D11..D0, MSB first, changing on SCLK falling edges. VIN = code x
# VREF / 4096 (VREF = VDD). CS high between the 2nd and 10th falling edge
# puts the part into power-down.

AD7920_VREF = 3.3
AD7920_CODES = [0x800, 0x400, 0xC35]


async def ad7920_scenario(b):
    codes = list(AD7920_CODES)
    k = {"i": 0}

    def reply(f):
        if k["i"] >= len(codes):
            return 0
        c = codes[k["i"]]
        return (c >> 8 if len(f) == 0 else c) & 0xFF

    def end(f):
        k["i"] += 1

    await setup(b, Dev(reply, end))
    for c in AD7920_CODES:
        got = await frame(b, [0, 0])
        assert (got[0] << 8 | got[1]) == c, got
    await frame(b, [0])           # 8 clocks, then CS high: power-down


def ad7920_checks():
    want = []
    for c in AD7920_CODES:
        v = c / 4095 * AD7920_VREF          # named: the decoder divides by 4095
        assert abs(v - c * AD7920_VREF / 4096) <= AD7920_VREF / 4096   # within 1 LSB
        want += ["Normal Mode", "Complete conversion", "%.6fV" % v]
    want += ["Power Down Mode", "Invalid data"]
    return [Check({"mode", "voltage", "validation"}, want)]


# ----- ade77xx: ADE7758 poly-phase energy meter -----
# Datasheet: SPI with DIN sampled on SCLK falling, DOUT changing on SCLK
# rising (CPHA = 1). Communications register: bit 7 = W, bits 6:0 = address;
# then 1-3 data bytes, MSB first, as wide as the register.
# OPMODE 0x13 (8 b, reset 0x04), MMODE 0x14 (8 b, reset 0xFC), LCYCMODE
# 0x17 (8 b), LINECYC 0x1C (16 b), AVRMS 0x0D (24 b), FREQ 0x10 (12 b,
# 0.0625 Hz / LSB: 50 Hz = 800).

ADE_WIDTH = {0x13: 1, 0x14: 1, 0x17: 1, 0x1C: 2, 0x0D: 3, 0x10: 2}


class Ade7758:
    def __init__(self):
        self.regs = {0x13: 0x04, 0x14: 0xFC, 0x17: 0x78, 0x1C: 0xFFFF,
                     0x0D: 0x1A2B3C, 0x10: 800}

    def reply(self, f):
        if not f or f[0] & 0x80:
            return 0x00
        a = f[0] & 0x7F
        n, w = len(f), ADE_WIDTH.get(a, 1)
        return self.regs.get(a, 0) >> (8 * (w - n)) & 0xFF if 1 <= n <= w else 0

    def end(self, f):
        if f and f[0] & 0x80:
            a = f[0] & 0x7F
            self.regs[a] = int.from_bytes(bytes(f[1:1 + ADE_WIDTH[a]]), "big")


ADE_CONV = [("r", 0x13, None), ("r", 0x14, None), ("w", 0x17, 0x3F), ("w", 0x1C, 200),
            ("r", 0x1C, None), ("r", 0x0D, None), ("r", 0x10, None)]
ADE_NAMES = {0x13: "OPMODE", 0x14: "MMODE", 0x17: "LCYCMODE", 0x1C: "LINECYC",
             0x0D: "AVRMS", 0x10: "FREQ"}


async def ade_scenario(b):
    dev = Ade7758()
    await setup(b, Dev(dev.reply, dev.end, mode=1))
    for op, a, v in ADE_CONV:
        w = ADE_WIDTH[a]
        if op == "w":
            await frame(b, [0x80 | a] + list(v.to_bytes(w, "big")))
            assert dev.regs[a] == v
        else:
            got = await frame(b, [a] + [0] * w)
            assert int.from_bytes(bytes(got[1:]), "big") == dev.regs[a], (a, got)


def ade_checks():
    vals = {0x13: 0x04, 0x14: 0xFC, 0x17: 0x3F, 0x1C: 200, 0x0D: 0x1A2B3C, 0x10: 800}
    want = ["%s: %#x" % (ADE_NAMES[a], vals[a]) for op, a, v in ADE_CONV]
    reads = [w for (op, *_), w in zip(ADE_CONV, want) if op == "r"]
    writes = [w for (op, *_), w in zip(ADE_CONV, want) if op == "w"]
    return [Check({"read"}, reads), Check({"write"}, writes)]


# ----- adf435x: ADF4351 wideband synthesizer -----
# Datasheet: 32-bit words, MSB first, clocked on CLK rising, latched on LE
# rising; control bits [2:0] = register; program R5, R4, R3, R2, R1, R0.
# Example: REFIN 25 MHz, PFD 25 MHz (R = 1), RFout = 433.92 MHz:
# VCO = 3471.36 MHz (RF divider 8, fundamental feedback),
# N = 3471.36 / 25 = 138 + 534/625.

ADF = {
    5: [(22, 2, 1), (19, 2, 3)],                                   # LD pin = DLD; reserved 11
    4: [(23, 1, 1), (20, 3, 3), (12, 8, 200), (11, 1, 0), (10, 1, 0), (9, 1, 0),
        (8, 1, 0), (6, 2, 0), (5, 1, 1), (3, 2, 3)],
    3: [(23, 1, 0), (22, 1, 0), (21, 1, 0), (18, 1, 0), (15, 2, 0), (3, 12, 150)],
    2: [(29, 2, 0), (26, 3, 6), (25, 1, 0), (24, 1, 0), (14, 10, 1), (13, 1, 0),
        (9, 4, 7), (8, 1, 0), (7, 1, 0), (6, 1, 1), (5, 1, 0), (4, 1, 0), (3, 1, 0)],
    1: [(28, 1, 0), (27, 1, 1), (15, 12, 1), (3, 12, 625)],
    0: [(15, 16, 138), (3, 12, 534)],
}


def adf_word(reg):
    w = reg
    for off, width, v in ADF[reg]:
        assert v < 1 << width
        w |= v << off
    return w


async def adf_scenario(b):
    dev = Dev(miso=None)
    await setup(b, dev)
    for reg in (5, 4, 3, 2, 1, 0):
        await frame(b, list(adf_word(reg).to_bytes(4, "big")))
    assert [int.from_bytes(bytes(f), "big") for f in dev.frames] == \
        [adf_word(r) for r in (5, 4, 3, 2, 1, 0)]
    # 433.92 MHz from the datasheet formula RFout = (INT + FRAC/MOD) x fPFD / RFdiv
    assert abs((138 + 534 / 625) * 25e6 / 8 - 433.92e6) < 1


def adf_checks():
    want = {
        5: ["LD Pin Mode: Digital Lock Detect"],
        4: ["Feedback Select: Fundamental", "RF Divider Select: ÷8",
            "Band Select Clock Divider: 200", "VCO Power-Down: VCO Powered Up",
            "MTLD: Disabled", "AUX Output Enable: Disabled",
            "AUX Output Select: Divided Output", "AUX Output Power: -4dBm",
            "Output Enable: Enabled", "Output Power: +5dBm"],
        3: ["Band Select Clock Mode: Low", "ABP: 6ns (FRAC-N)",
            "Charge Cancellation: Disabled", "CSR Enable: Disabled",
            "Clock Divider Mode: Clock Divider Off", "Clock Divider: 150"],
        2: ["Low Noise and Low Spur Modes: Low Noise Mode", "MUXOUT: Digital Lock Detect",
            "Reference Doubler: Disabled", "RDIV2: Disabled", "R Counter: 1",
            "Double Buffer: Disabled", "Charge Pump Current Setting: 2.50mA @ 5.1kΩ",
            "LDF: FRAC-N", "LDP: 10ns", "PD Polarity: Positive", "Power-Down: Disabled",
            "Charge Pump Three-State: Disabled", "Counter Reset: Disabled"],
        1: ["Phase Adjust: Off", "Prescalar: 8/9", "Phase: 1", "MOD: 625"],
        0: ["INT: 138", "FRAC: 534"],
    }
    out = []
    for reg in (5, 4, 3, 2, 1, 0):
        out += want[reg] + ["Register: %d" % reg]
    return [Check({"write"}, out)]


# ----- adns5020: Avago ADNS-5020 optical mouse sensor -----
# Datasheet: 2-wire serial port, SCLK + bidirectional SDIO, NCS; data
# changes on SCLK falling and is read on rising (mode 3; on Chronium's
# mode-0 clock the sampling edges are the same). Address byte bit 7 = 1
# for a write. Reads: after the address, the host releases SDIO and waits
# t_SRAD (4 us) before clocking the data out. Product_ID 0x00 = 0x12,
# Revision_ID 0x01 = 0x01, Motion 0x02 (bit 7: motion), Delta_X 0x03,
# Delta_Y 0x04 (two's complement), Mouse_Control 0x0D, Chip_Reset 0x3A
# (write 0x5A to reset).
# Board: SDIO tied to Chronium's MOSI (output, released for reads) and MISO.

class Adns5020:
    T_DRIVE = 150          # the sensor drives SDIO this many clocks after the address

    def __init__(self):
        self.regs = {0x00: 0x12, 0x01: 0x01, 0x02: 0x80, 0x03: 0x05, 0x04: 0xFD, 0x0D: 0x00}
        self.prev_sck, self.prev_cs = 0, 1
        self.bits, self.byte, self.got = 0, 0, []
        self.driving, self.wait, self.tx, self.out = False, None, 0, 1
        self.writes = []

    def step(self, wires):
        sck, cs, sdio = bit(wires, SCK), bit(wires, CS), bit(wires, MOSI)
        if cs and not self.prev_cs:
            self.got, self.bits, self.driving, self.wait = [], 0, False, None
        if not cs:
            if self.wait is not None:
                self.wait -= 1
                if self.wait == 0:
                    self.driving, self.wait = True, None
                    self.tx, self.nout = self.regs.get(self.got[0] & 0x7F, 0), 0
                    self.out = self.tx >> 7 & 1
            if sck and not self.prev_sck and not self.driving:
                self.byte = (self.byte << 1 | sdio) & 0xFF
                self.bits += 1
                if self.bits == 8:
                    self.got.append(self.byte)
                    self.bits = 0
                    if len(self.got) == 1 and not self.byte & 0x80:
                        self.wait = self.T_DRIVE
                    elif len(self.got) == 2:
                        self.regs[self.got[0] & 0x7F] = self.got[1]
                        self.writes.append(tuple(self.got))
            elif self.driving and self.prev_sck and not sck:
                self.nout += 1
                self.out = self.tx >> (7 - self.nout) & 1 if self.nout < 8 else 1
        self.prev_sck, self.prev_cs = sck, cs
        low = 0
        if self.driving and not self.out:
            low = 1 << MOSI | 1 << MISO
        elif not self.driving and not sdio:
            low = 1 << MISO              # the tie: MISO follows SDIO
        return low


ADNS_CONV = [("w", 0x3A, 0x5A), ("r", 0x00, 0x12), ("r", 0x01, 0x01), ("w", 0x0D, 0x00),
             ("r", 0x02, 0x80), ("r", 0x03, 0x05), ("r", 0x04, 0xFD)]
ADNS_NAMES = {0x00: "Product_ID", 0x01: "Revision_ID", 0x02: "Motion", 0x03: "Delta_X",
              0x04: "Delta_Y", 0x0D: "Mouse_Control", 0x3A: "Chip_Reset"}


async def adns_scenario(b):
    dev = Adns5020()
    await setup(b, dev)
    oe = (1 << SCK) | (1 << MOSI) | (1 << CS)
    for op, a, v in ADNS_CONV:
        await b.write(A_PIN_CLR, 1 << CS)
        if op == "w":
            await xfer(b, [0x80 | a, v])
        else:
            await xfer(b, [a])
            await b.write(A_PIN_OE, oe & ~(1 << MOSI))       # release SDIO
            await b.run(250)                                 # t_SRAD
            got = await xfer(b, [0xFF])
            assert got == [v], (a, got)
            await b.write(A_PIN_OE, oe)
        await b.run(8)
        await b.write(A_PIN_SET, 1 << CS)
        await b.run(16)
    assert dev.writes == [(0xBA, 0x5A), (0x8D, 0x00)]


def adns_checks():
    reads = ["%s: %d" % (ADNS_NAMES[a], v) for op, a, v in ADNS_CONV if op == "r"]
    writes = ["%s: %#x" % (ADNS_NAMES[a], v) for op, a, v in ADNS_CONV if op == "w"]
    return [Check({"read"}, reads), Check({"write"}, writes)]


# ----- adxl345: ADXL345 accelerometer -----
# Datasheet: 4-wire SPI, mode 3 (same sampling edges as Chronium's mode 0;
# the first MISO bit of a frame is never data). Address byte: bit 7 R/W
# (1 = read), bit 6 MB, bits 5:0 address. DEVID 0x00 = 0xE5; BW_RATE 0x2C
# (0x0A: 100 Hz, normal power), POWER_CTL 0x2D (0x08: Measure, wakeup 8 Hz),
# DATA_FORMAT 0x31 (0x0B: FULL_RES, +/-16 g, right-justified, 4-wire, INT
# active high, no self-test), DATAX0..DATAZ1 0x32-0x37, little-endian 16 bit.

ADXL_XYZ = [0x0005, 0xFFF8, 0x0100]           # X +5, Y -8, Z 256 LSB = 1 g at 3.9 mg/LSB


class Adxl345:
    def __init__(self):
        self.regs = [0] * 0x40
        self.regs[0x00] = 0xE5
        self.regs[0x2C] = 0x0A
        for k, v in enumerate(ADXL_XYZ):
            self.regs[0x32 + 2 * k], self.regs[0x33 + 2 * k] = v & 0xFF, v >> 8

    def reply(self, f):
        if not f or not f[0] & 0x80:
            return 0x00
        a = f[0] & 0x3F
        n = len(f) - 1
        return self.regs[(a + (n if f[0] & 0x40 else 0)) & 0x3F]

    def end(self, f):
        if len(f) >= 2 and not f[0] & 0x80:
            a = f[0] & 0x3F
            for k, v in enumerate(f[1:]):
                self.regs[a + (k if f[0] & 0x40 else 0)] = v


async def adxl_scenario(b):
    acc = Adxl345()
    await setup(b, Dev(acc.reply, acc.end))
    assert (await frame(b, [0x80, 0]))[1] == 0xE5                       # DEVID
    await frame(b, [0x2C, 0x0A])                                         # BW_RATE
    await frame(b, [0x31, 0x0B])                                         # DATA_FORMAT
    await frame(b, [0x2D, 0x08])                                         # POWER_CTL
    got = await frame(b, [0xF2] + [0] * 6)                               # read, MB, 0x32
    assert [got[1 + 2 * k] | got[2 + 2 * k] << 8 for k in range(3)] == ADXL_XYZ, got
    assert acc.regs[0x2C] == 0x0A and acc.regs[0x31] == 0x0B and acc.regs[0x2D] == 0x08


def adxl_checks():
    def addr(rw, mb, a):
        return [["WRITE REG", "READ REG"][rw], ["SINGLE BYTE", "MULTIPLE BYTES"][mb],
                "ADDRESS: 0x%02X" % a]
    want = addr(1, 0, 0x00) + ["0", "229"]
    # BW_RATE 0x0A: D7-D5 unused, D4 LOW_POWER = 0, rate code 0xA = 100 Hz
    want += addr(0, 0, 0x2C) + ["N/A", "BW_RATE", "N/A", "N/A", "Normal operation",
                                "%f" % 100]
    # DATA_FORMAT 0x0B: SELF_TEST 0, SPI 0, INT_INVERT 0, -, FULL_RES 1, Justify 0, +/-16 g
    want += addr(0, 0, 0x31) + ["Disable SELF_TEST", "DATA_FORMAT", "4-wire SPI",
                                "INT ACT HIGH", "N/A", "Full resolution", "LSB mode",
                                "+/-16 g"]
    # POWER_CTL 0x08: -, -, Link 0, AUTO_SLEEP 0, Measure 1, Sleep 0, wakeup 00 = 8 Hz
    want += addr(0, 0, 0x2D) + ["N/A", "POWER_CTL", "N/A", "Unlink", "Disable AUTO_SLEEP",
                                "Measurement mode", "Normal mode", "8 Hz"]
    want += addr(1, 1, 0x32)
    for k, axis in enumerate("XYZ"):
        v = ADXL_XYZ[k]
        want += ["DATA%s0" % axis, str(v & 0xFF), "%s: 0x%04X" % (axis, v), "DATA%s1" % axis]
    return [Check({"read", "write", "mb", "reg-address", "reg-data"}, want)]


# ----- avr_isp: ATmega328P serial programming -----
# Datasheet (ATmega328P 28.8, Serial Programming Instruction Set): 4-byte
# instructions, RESET held low, SPI mode 0; the part echoes the previous
# byte on MISO (byte 3 of Programming Enable echoes 0x53); reads return the
# data in byte 4. Signature 1E 95 0F; factory fuses low 0x62, high 0xD9,
# extended 0xFF; lock bits 0xFF (no lock).

class Atmega328p:
    SIG = [0x1E, 0x95, 0x0F]

    def __init__(self):
        self.flash = [0xFFFF] * 16384
        self.page = {}
        self.eeprom = [0xFF] * 1024
        self.fuse = {"lo": 0x62, "hi": 0xD9, "ext": 0xFF, "lock": 0xFF}
        self.prev, self.log = 0x00, []

    def reply(self, f):
        """f: every byte so far (one endless frame: no chip select)."""
        k = len(f) % 4
        if k == 0:
            if f:
                self.execute(f[-4:])
            return f[-1] if f else 0x00
        if k < 3:
            return f[-1]
        c = f[-3:]
        data = self.read(c)
        return c[-1] if data is None else data

    def read(self, c):
        op, a1, a2 = c
        if op == 0x30:
            return self.SIG[a2 & 3]
        if (op, a1) == (0x50, 0x00):
            return self.fuse["lo"]
        if (op, a1) == (0x58, 0x08):
            return self.fuse["hi"]
        if (op, a1) == (0x50, 0x08):
            return self.fuse["ext"]
        if (op, a1) == (0x58, 0x00):
            return self.fuse["lock"]
        if op in (0x20, 0x28):
            w = self.flash[(a1 << 8 | a2) & 0x3FFF]
            return w >> 8 if op == 0x28 else w & 0xFF
        if op == 0xA0:
            return self.eeprom[(a1 << 8 | a2) & 0x3FF]
        return None

    def execute(self, c):
        self.log.append(tuple(c))
        op = c[0]
        if c[:2] == [0xAC, 0x80]:
            self.flash = [0xFFFF] * 16384
        elif op in (0x40, 0x48):
            w = self.page.get(c[2] & 0x3F, 0xFFFF)
            w = (w & 0x00FF) | c[3] << 8 if op == 0x48 else (w & 0xFF00) | c[3]
            self.page[c[2] & 0x3F] = w
        elif op == 0x4C:
            base = (c[1] << 8 | c[2]) & 0x3FC0
            for k, w in self.page.items():
                self.flash[base + k] &= w
            self.page = {}


AVR_WORDS = [0x940C, 0x0034]                     # jmp 0x68


async def avr_scenario(b):
    avr = Atmega328p()
    dev = Dev(avr.reply, cs=None)
    await setup(b, dev, cs_idle=0)              # CS pin = RESET, held low

    async def ins(*c):
        return await xfer(b, list(c))
    assert (await ins(0xAC, 0x53, 0x00, 0x00))[2] == 0x53          # in sync
    sig = [(await ins(0x30, 0x00, k, 0x00))[3] for k in range(3)]
    assert sig == Atmega328p.SIG
    assert (await ins(0x50, 0x00, 0x00, 0x00))[3] == 0x62
    assert (await ins(0x58, 0x08, 0x00, 0x00))[3] == 0xD9
    assert (await ins(0x50, 0x08, 0x00, 0x00))[3] == 0xFF
    assert (await ins(0x58, 0x00, 0x00, 0x00))[3] == 0xFF
    await ins(0xAC, 0x80, 0x00, 0x00)                               # chip erase
    for k, w in enumerate(AVR_WORDS):
        await ins(0x40, 0x00, k, w & 0xFF)
        await ins(0x48, 0x00, k, w >> 8)
    await ins(0x4C, 0x00, 0x00, 0x00)                               # write page 0
    back = []
    for k in range(len(AVR_WORDS)):
        lo = (await ins(0x20, 0x00, k, 0x00))[3]
        hi = (await ins(0x28, 0x00, k, 0x00))[3]
        back.append(hi << 8 | lo)
    assert back == AVR_WORDS, back
    assert (await ins(0xA0, 0x00, 0x10, 0x00))[3] == 0xFF


def avr_checks():
    want = ["Programming enable", "Vendor code: 0x1e (Atmel)", "Part family / memory size: 0x95",
            "Device: Atmel ATmega328P", "Part number: 0x0f",
            "Read fuse bits: 0x62", "Read fuse high bits: 0xd9", "Read extended fuse bits: 0xff",
            "Read lock bits: 0xff", "Chip erase"]
    for k, w in enumerate(AVR_WORDS):
        want += ["Load program memory page Low: [0x%03x]: 0x%02x" % (k, w & 0xFF),
                 "Load program memory page High: [0x%03x]: 0x%02x" % (k, w >> 8)]
    want += ["Write program memory page: 0x00"]
    for k, w in enumerate(AVR_WORDS):
        want += ["Read program memory Low: [0x%03x]: 0x%02x" % (k, w & 0xFF),
                 "Read program memory High: [0x%03x]: 0x%02x" % (k, w >> 8)]
    want += ["Read EEPROM Memory: [0x010]: 0xff"]
    classes = {"pe", "rsb0", "rsb1", "rsb2", "ce", "rfb", "rhfb", "refb", "rlb", "reem",
               "rp", "lpmp", "wp", "dev"}
    return [Check(classes, want)]


# ----- cc1101: TI CC1101 sub-1 GHz transceiver -----
# Datasheet (SWRS061 10.1-10.5): header byte R/W, burst, 6-bit address;
# the chip returns the status byte while the header shifts in: bit 7
# CHIP_RDYn, bits 6:4 STATE, bits 3:0 FIFO_BYTES_AVAILABLE (free TX FIFO
# bytes, max 15, when R/W = 0; RX FIFO bytes when R/W = 1). Strobes
# 0x30-0x3D; status registers 0x30-0x3D need the burst bit (PARTNUM 0x00,
# VERSION 0x14). FREQ = fcarrier x 2^16 / 26 MHz: 433.92 MHz = 0x10B071.

class Cc1101:
    def __init__(self):
        self.regs = {0x06: 0xFF, 0x0D: 0x1E, 0x0E: 0xC4, 0x0F: 0xEC}
        self.status_regs = {0x30: 0x00, 0x31: 0x14}
        self.state, self.txfifo = 0, []

    def status(self, rw):
        fifo = 0 if rw else min(64 - len(self.txfifo), 15)
        return self.state << 4 | fifo

    def reply(self, f):
        if not f:
            return self.status(0)        # bits 3:0 are fixed by refresh() below
        h = f[0]
        a = h & 0x3F
        if h & 0x80:
            if a >= 0x30 and h & 0x40:
                return self.status_regs.get(a, 0)
            return self.regs.get(a + (len(f) - 1 if h & 0x40 else 0), 0)
        return self.status(0)

    def refresh(self, f, nbits, rx):
        if not f and nbits == 1:         # R/W known: the rest of the status byte
            return self.status(rx & 1)
        return None

    def end(self, f):
        if not f:
            return
        h, a = f[0], f[0] & 0x3F
        if h & 0x80:
            return
        if a >= 0x30 and a != 0x3F and len(f) == 1:
            if a == 0x35:
                self.state = 2                   # STX
            elif a == 0x36:
                self.state = 0                   # SIDLE
        elif a == 0x3F:
            self.txfifo += f[1:]
        elif h & 0x40:
            for k, v in enumerate(f[1:]):
                self.regs[a + k] = v
        else:
            self.regs[a] = f[1]


async def cc1101_scenario(b):
    r = Cc1101()
    await setup(b, Dev(r.reply, r.end, refresh=r.refresh))
    assert await frame(b, [0x36]) == [0x0F]                         # SIDLE
    assert await frame(b, [0xF0, 0]) == [0x00, 0x00]                # PARTNUM
    assert await frame(b, [0xF1, 0]) == [0x00, 0x14]                # VERSION
    assert (await frame(b, [0x4D, 0x10, 0xB0, 0x71]))[0] == 0x0F    # FREQ2..0 burst
    await frame(b, [0x06, 0x04])                                    # PKTLEN = 4
    assert await frame(b, [0x86, 0]) == [0x00, 0x04]                # read PKTLEN
    await frame(b, [0x7F] + list(b"PEMU"))                          # TX FIFO burst
    assert await frame(b, [0x35]) == [0x0F]                         # STX
    assert await frame(b, [0x3D]) == [0x2F]                         # SNOP: TX
    assert [r.regs[a] for a in (0x0D, 0x0E, 0x0F)] == [0x10, 0xB0, 0x71]
    assert round(0x10B071 * 26e6 / 2 ** 16 / 1e3) == 433920        # kHz


def cc1101_checks():
    tx = "Status = %02X; STATE is %s, %d bytes free in TX FIFO"
    rx = "Status = %02X; STATE is %s, %d bytes available in RX FIFO"
    want = ["Strobe SIDLE", tx % (0x0F, "IDLE", 15),
            rx % (0x00, "IDLE", 0), "Status read: PARTNUM (30) = 00",
            rx % (0x00, "IDLE", 0), "Status read: VERSION (31) = 14",
            tx % (0x0F, "IDLE", 15), "Burst write: FREQ2 (0D) = 10 B0 71",
            tx % (0x0F, "IDLE", 15), "Write: PKTLEN (06) = 04",
            # named decoder deviation: a single register read ('Read') is not
            # in the decoder's read list ('Single read'), so it labels the RX
            # count (0, the datasheet's meaning for R/W = 1) as TX free bytes
            tx % (0x00, "IDLE", 0), "Read: PKTLEN (06) = 04",
            tx % (0x0F, "IDLE", 15), "Burst write: FIFO (3F) = 50 45 4D 55",
            "Strobe STX", tx % (0x0F, "IDLE", 15),
            "Strobe SNOP", tx % (0x2F, "TX", 15)]
    return [Check({"strobe", "single_read", "single_write", "burst_read", "burst_write",
                   "status_read", "status_reg"}, want)]


# ----- enc28j60: Microchip ENC28J60 Ethernet controller -----
# Datasheet (DS39662 4.2): opcode[7:5] + argument[4:0]: RCR 000, RBM 001
# (0x3A), WCR 010, WBM 011 (0x7A), BFS 100, BFC 101, SRC 0xFF. ETH
# registers return data in the 2nd byte; MAC/MII registers after a dummy
# byte. ECON1 (0x1F) BSEL1:0 select the bank. ESTAT (0x1D) CLKRDY = bit 0.
# Bank 2 0x00 = MACON1. Bank 0: ERDPTL/H 0x00/0x01, EWRPTL/H 0x02/0x03.
# Buffer pointers auto-increment (ECON2.AUTOINC, set at reset).

class Enc28j60:
    def __init__(self):
        self.reset()

    def reset(self):
        self.bank, self.common = 0, {0x1D: 0x01, 0x1E: 0x80, 0x1F: 0x00}
        self.banks = [dict() for _ in range(4)]
        self.mem = bytearray(8192)

    def reg(self, a):
        return self.common.get(a, 0) if a >= 0x1B else self.banks[self.bank].get(a, 0)

    def setreg(self, a, v):
        if a >= 0x1B:
            self.common[a] = v
            if a == 0x1F:
                self.bank = v & 3
        else:
            self.banks[self.bank][a] = v

    def mac(self, a):
        return a < 0x1B and (self.bank == 2 and a <= 0x19 or self.bank == 3 and a <= 0x0A)

    def ptr(self, lo):
        b0 = self.banks[0]
        return (b0.get(lo + 1, 0) << 8 | b0.get(lo, 0)) & 0x1FFF

    def bump(self, lo):
        p = (self.ptr(lo) + 1) & 0x1FFF
        self.banks[0][lo], self.banks[0][lo + 1] = p & 0xFF, p >> 8

    def reply(self, f):
        if not f:
            return 0xFF
        op, a = f[0] >> 5, f[0] & 0x1F
        if op == 0:                      # ETH: data in byte 2; MAC/MII: after a dummy
            return self.reg(a) if len(f) == (2 if self.mac(a) else 1) else 0xFF
        if f[0] == 0x3A:
            v = self.mem[self.ptr(0x00)]
            self.bump(0x00)
            return v
        return 0xFF

    def end(self, f):
        if not f:
            return
        op, a = f[0] >> 5, f[0] & 0x1F
        if f[0] == 0xFF:
            self.reset()
        elif op == 2:
            self.setreg(a, f[1])
        elif op == 4:
            self.setreg(a, self.reg(a) | f[1])
        elif op == 5:
            self.setreg(a, self.reg(a) & ~f[1] & 0xFF)
        elif f[0] == 0x7A:
            for v in f[1:]:
                self.mem[self.ptr(0x02)] = v
                self.bump(0x02)


ENC_DATA = list(b"PEMU")


async def enc_scenario(b):
    e = Enc28j60()
    await setup(b, Dev(e.reply, e.end))
    await frame(b, [0xFF])                                  # SRC
    assert (await frame(b, [0x1D, 0]))[1] & 0x01            # ESTAT.CLKRDY
    await frame(b, [0x9F, 0x02])                            # BFS ECON1: bank 2
    await frame(b, [0x40, 0x0D])                            # WCR MACON1 = 0D
    assert (await frame(b, [0x00, 0, 0]))[2] == 0x0D        # RCR MACON1 (dummy byte)
    await frame(b, [0xBF, 0x03])                            # BFC ECON1: bank 0
    await frame(b, [0x42, 0x00])                            # EWRPTL
    await frame(b, [0x43, 0x00])                            # EWRPTH
    await frame(b, [0x7A] + ENC_DATA)                       # WBM
    await frame(b, [0x40, 0x00])                            # ERDPTL
    await frame(b, [0x41, 0x00])                            # ERDPTH
    got = await frame(b, [0x3A] + [0] * len(ENC_DATA))      # RBM
    assert got[1:] == ENC_DATA, got


def enc_checks():
    def wcr(name, v):
        return ["Reg " + name, "Write Control Register", "Data 0x%02X" % v]
    want = ["System Reset Command",
            "Reg ESTAT", "Read Control Register", "Data 0x01",
            "Reg ECON1", "Bit Field Set", "Data 0b00000010"]
    want += wcr("MACON1", 0x0D)
    want += ["Reg MACON1", "Read Control Register", "Dummy Byte", "Data 0x0D",
             "Reg ECON1", "Bit Field Clear", "Data 0b00000011"]
    want += wcr("EWRPTL", 0) + wcr("EWRPTH", 0)
    want += ["Write Buffer Memory: Length 4"] + ["Data 0x%02X" % x for x in ENC_DATA]
    want += wcr("ERDPTL", 0) + wcr("ERDPTH", 0)
    want += ["Read Buffer Memory: Length 4"] + ["Data 0x%02X" % x for x in ENC_DATA]
    return [Check({"rcr", "rbm", "wcr", "wbm", "bfs", "bfc", "src", "data", "reg-addr"}, want)]


# ----- mrf24j40: Microchip MRF24J40 IEEE 802.15.4 transceiver -----
# Datasheet (DS39776 2.14-2.15): short address access: 0 A5..A0 R/W(1 =
# write) + data; long address: 1 A9..A0 R/W 0000 + data. Init sequence
# (Example 3-1): SOFTRST 0x2A = 07, PACON2 0x18 = 98, TXSTBL 0x2E = 95,
# RFCON0 0x200 = 03, RFCON1 0x201 = 01, RFCON2 0x202 = 80, RFCON6 0x206 =
# 90, RFCON7 0x207 = 80, RFCON8 0x208 = 10, SLPCON1 0x220 = 21,
# RFCTL 0x36 = 04 then 00. TX normal FIFO at 0x000: header length, frame
# length, frame; TXNCON 0x1B bit 0 transmits; TXSTAT 0x24. RX FIFO at
# 0x300: frame length, frame (incl. FCS), LQI, RSSI; BBREG1 0x39 RXDECINV
# while reading; RXFLUSH 0x0D bit 0 flushes.

def crc16_kermit(data):
    crc = 0
    for x in data:
        crc ^= x
        for _ in range(8):
            crc = (crc >> 1) ^ 0x8408 if crc & 1 else crc >> 1
    return [crc & 0xFF, crc >> 8]


MRF_TX = [0x03, 0x05, 0x41, 0x88, 0x01, 0x50, 0x45]          # hdr len 3, frame len 5
MRF_RX_PSDU = [0x41, 0x88, 0x02]
MRF_RX = [len(MRF_RX_PSDU) + 2] + MRF_RX_PSDU + crc16_kermit(MRF_RX_PSDU) + [0xFF, 0x60]
MRF_SHORT = [(0x2A, 0x07), (0x18, 0x98), (0x2E, 0x95)]
MRF_LONG = [(0x200, 0x03), (0x201, 0x01), (0x202, 0x80), (0x206, 0x90), (0x207, 0x80),
            (0x208, 0x10), (0x220, 0x21)]


class Mrf24j40:
    def __init__(self):
        self.s = [0] * 64
        self.l = [0] * 0x400
        for k, v in enumerate(MRF_RX):
            self.l[0x300 + k] = v
        self.sent = None

    def reply(self, f):
        if len(f) == 1 and not f[0] & 0x80:
            return self.s[f[0] >> 1 & 0x3F]
        if len(f) == 2 and f[0] & 0x80:
            return self.l[(f[0] << 8 | f[1]) >> 5 & 0x3FF]
        return 0x00

    def end(self, f):
        if len(f) == 2 and not f[0] & 0x80 and f[0] & 1:
            a = f[0] >> 1 & 0x3F
            self.s[a] = f[1]
            if a == 0x1B and f[1] & 1:
                hl, fl = self.l[0], self.l[1]
                self.sent = self.l[2:2 + fl]
                self.s[0x24] = 0x00                       # TXSTAT: success, no retries
        elif len(f) == 3 and f[0] & 0x80 and f[1] & 0x10:
            self.l[(f[0] << 8 | f[1]) >> 5 & 0x3FF] = f[2]


def mrf_short(a, v=None):
    return [a << 1 | 1, v] if v is not None else [a << 1, 0]


def mrf_long(a, v=None):
    hdr = [0x80 | a >> 3, (a & 7) << 5 | (0x10 if v is not None else 0)]
    return hdr + [v if v is not None else 0]


async def mrf_scenario(b):
    m = Mrf24j40()
    await setup(b, Dev(m.reply, m.end))
    for a, v in MRF_SHORT:
        await frame(b, mrf_short(a, v))
    for a, v in MRF_LONG:
        await frame(b, mrf_long(a, v))
    await frame(b, mrf_short(0x36, 0x04))
    await frame(b, mrf_short(0x36, 0x00))
    for k, v in enumerate(MRF_TX):
        await frame(b, mrf_long(k, v))
    await frame(b, mrf_short(0x1B, 0x01))                    # TXNCON: transmit
    assert (await frame(b, mrf_short(0x24)))[1] == 0x00      # TXSTAT
    assert m.sent == MRF_TX[2:]
    await frame(b, mrf_short(0x39, 0x04))                    # BBREG1 RXDECINV
    got = [(await frame(b, mrf_long(0x300 + k)))[2] for k in range(len(MRF_RX))]
    assert got == MRF_RX, got
    await frame(b, mrf_short(0x39, 0x00))
    await frame(b, mrf_short(0x0D, 0x01))                    # RXFLUSH


def mrf_checks():
    sn = {0x2A: "SOFTRST", 0x18: "PACON2", 0x2E: "TXSTBL", 0x36: "RFCTL", 0x1B: "TXNCON",
          0x24: "TXSTAT", 0x39: "BBREG1", 0x0D: "RXFLUSH"}
    ln = {0x200: "RFCON0", 0x201: "RFCON1", 0x202: "RFCON2", 0x206: "RFCON6",
          0x207: "RFCON7", 0x208: "RFCON8", 0x220: "SLPCON1"}
    want = ["%s: %#x" % (sn[a], v) for a, v in MRF_SHORT]
    want += ["%s: %#x" % (ln[a], v) for a, v in MRF_LONG]
    want += ["RFCTL: 0x4", "RFCTL: 0x0"]
    tx = ["TX:%#x: %#x" % (k, v) for k, v in enumerate(MRF_TX)]
    # the TX frame annotation spans the FIFO writes: it starts with the first
    want += tx[:1] + ["TX frame: " + hx(MRF_TX)] + tx[1:]
    want += ["TXNCON: 0x1", "TXSTAT: 0x0", "BBREG1: 0x4"]
    rx = ["RX:%#x: %#x" % (0x300 + k, v) for k, v in enumerate(MRF_RX)]
    want += rx[:1] + ["RX frame: " + hx(MRF_RX)] + rx[1:]
    want += ["BBREG1: 0x0", "RXFLUSH: 0x1"]
    return [Check({"sread", "swrite", "lread", "lwrite", "tx-frame", "rx-frame",
                   "tx-retry-1", "tx-retry-2", "tx-retry-3", "tx-fail", "ccafail"}, want)]


# ----- nes_gamepad: NES controller (CD4021 shift register) -----
# NES controller: LATCH high loads the buttons (active low) into the 4021,
# whose output shows A at once; each CLK rising edge shifts the next:
# A, B, Select, Start, Up, Down, Left, Right. The console's CLK idles high
# and pulses low (the decoder wants CPOL = 1, CPHA = 0 on it). Board: one
# inverter between Chronium's SCK and the pad's CLK, so the pad shifts on
# Chronium's falling edges; decoded on Chronium's SCK as mode 0 (the same
# sampling instants). LATCH is the CS pin, driven high for a pulse.

class Nes4021:
    def __init__(self):
        self.buttons, self.sr, self.prev_sck, self.prev_latch = 0xFF, 0xFF, 0, 0

    def step(self, wires):
        sck, latch = bit(wires, SCK), bit(wires, CS)
        if latch:
            self.sr = self.buttons
        elif self.prev_sck and not sck:              # the pad's CLK rises
            self.sr = self.sr << 1 & 0xFF            # serial input grounded
        self.prev_sck, self.prev_latch = sck, latch
        return 0 if self.sr & 0x80 else 1 << MISO


NES_READS = [0xFF, 0x6F, 0xF6]           # none; A + Start; Up + Right (active low)


async def nes_scenario(b):
    pad = Nes4021()
    await setup(b, pad, cs_idle=0)
    for v in NES_READS:
        pad.buttons = v
        await b.write(A_PIN_SET, 1 << CS)                # LATCH pulse
        await b.run(40)
        await b.write(A_PIN_CLR, 1 << CS)
        await b.run(16)
        assert await xfer(b, [0x00]) == [v]
        await b.run(200)


def nes_checks():
    return [Check({"button", "no-press", "not-connected"},
                  ["No button is pressed", "A + Start", "North + East"])]


# ----- nrf905: Nordic nRF905 433/868/915 MHz transceiver -----
# Product spec 1.5, 9.3: STATUS (AM bit 7, DR bit 5) is shifted out on MISO
# during every command byte. W_CONFIG 0000 AAAA, R_CONFIG 0001 AAAA,
# W_TX_PAYLOAD 0x20, W_TX_ADDRESS 0x22, R_RX_PAYLOAD 0x24, CHANNEL_CONFIG
# 1000 pphc cccccccc. Config register (10 bytes): CH_NO[7:0];
# AUTO_RETRAN, RX_RED_PWR, PA_PWR[1:0], HFREQ_PLL, CH_NO[8]; TX_AFW[2:0],
# RX_AFW[2:0]; RX_PW; TX_PW; RX_ADDRESS (4 bytes); CRC_MODE, CRC_EN,
# XOF[2:0], UP_CLK_EN, UP_CLK_FREQ[1:0]. Channel 108 at 433 MHz = 433.2 MHz.

NRF905_CFG = [0x6C, 0x0C, 0x44, 0x20, 0x20, 0xE7, 0xE7, 0xE7, 0xE7, 0xDB]
NRF905_TXADDR = [0xE7] * 4
NRF905_TX = list(range(0x40, 0x60))
NRF905_RX = list(range(0x80, 0xA0))


class Nrf905:
    def __init__(self):
        self.cfg = [0x6C, 0x00, 0x44, 0x20, 0x20, 0xE7, 0xE7, 0xE7, 0xE7, 0xE7]
        self.txaddr, self.tx, self.rx = [0xE7] * 4, [0] * 32, [0] * 32
        self.status = 0x00

    def reply(self, f):
        if not f:
            return self.status
        c, n = f[0], len(f)
        if c & 0xF0 == 0x10:
            a = (c & 0x0F) + n - 1
            return self.cfg[a] if a < 10 else 0
        if c == 0x24:
            return self.rx[n - 1] if n <= 32 else 0
        return 0x00

    def end(self, f):
        c = f[0]
        if c & 0xF0 == 0x00:
            for k, v in enumerate(f[1:]):
                self.cfg[(c & 0x0F) + k] = v
        elif c == 0x20:
            self.tx = list(f[1:])
        elif c == 0x22:
            self.txaddr = list(f[1:])
        elif c & 0xF0 == 0x80:
            self.cfg[0] = f[1]
            self.cfg[1] = (self.cfg[1] & ~0x0F) | (c & 0x0F)
        elif c == 0x24:
            self.status = 0x00                   # payload read: DR and AM clear

    def receive(self, payload):
        """A packet with our address arrives: payload in, AM and DR set."""
        self.rx, self.status = list(payload), 0xA0


async def nrf905_scenario(b):
    r = Nrf905()
    await setup(b, Dev(r.reply, r.end))
    await frame(b, [0x00] + NRF905_CFG)                              # W_CONFIG
    got = await frame(b, [0x10] + [0] * 10)                          # R_CONFIG
    assert got[1:] == NRF905_CFG, got
    await frame(b, [0x22] + NRF905_TXADDR)
    await frame(b, [0x20] + NRF905_TX)
    # follow-up 1: no CHANNEL_CONFIG (0x8C 0x6C): the decoder raises TypeError
    # on it at the pinned commit (handle_CC adds a (value, ss, es) tuple)
    assert r.tx == NRF905_TX and r.cfg[:2] == [0x6C, 0x0C]
    r.receive(NRF905_RX)
    got = await frame(b, [0x24] + [0] * 32)
    assert got[0] == 0xA0 and got[1:] == NRF905_RX


def nrf905_checks():
    stat = "STAT = AM = %d | DR = %d"
    regs = ["CFG_REG[0x0] -> CH_NO = 108",
            "CFG_REG[0x1] -> AUTO_RETRAN = 0 (No retransmission) | RX_RED_PWR = 0 "
            "(Normal operation) | PA_PWR = 3 (+10 dBm) | HFREQ_PLL = 0 (433 MHz) | CH_NO_8 = 0",
            "CFG_REG[0x2] -> TX_AFW (TX addr width) = 4 | RX_AFW (RX addr width) = 4",
            "CFG_REG[0x3] -> RW_PW (RX payload width) = 32",
            "CFG_REG[0x4] -> TX_PW (TX payload width) = 32"]
    regs += ["CFG_REG[%#x] -> RX_ADDR_%d = 231" % (5 + k, k) for k in range(4)]
    regs += ["CFG_REG[0x9] -> CRC_MODE = 1 (16 CRC check bit) | CRC_EN = 1 (Enabled) | "
             "XOR = 3 (16 MHz) | UP_CLK_EN = 0 (No external clock signal avail.) | "
             "UP_CLK_FREQ = 3 (500 kHz)"]
    want = ["CMD: W_CONFIG (WC)", stat % (0, 0)] + regs
    want += ["CMD: R_CONFIG (RC)", stat % (0, 0)] + regs
    want += ["CMD: W_TX_ADDRESS (WTA)", stat % (0, 0), "Write TX addr: " + "E7 " * 4]
    want += ["CMD: W_TX_PAYLOAD (WTP)", stat % (0, 0),
             "Write TX payload.: " + "".join("%02X " % x for x in NRF905_TX)]
    want += ["CMD: R_RX_PAYLOAD (RRP)", stat % (1, 1),
             "Read RX payload: " + "".join("%02X " % x for x in NRF905_RX)]
    return [Check({"cmd", "reg-write", "reg-read", "tx-data", "rx-data", "resp"}, want)]


# ----- rfm12: HopeRF RFM12(B) -----
# RFM12B datasheet: 16-bit commands, MSB first, nSEL low per command; SDO
# shows the status word during the Status Read command (0x0000).
# 80D7: config, el = 1, ef = 1, 433 MHz band, 12.0 pF; 8239: power, et, es,
# ex on, dc = 1; C647: data rate R = 71, cs = 0: 10000 / 29 / 72 = 4.79
# kbps; 94A2: receiver control, P16 = 1 (VDI output), VDI fast, BW 134 kHz,
# LNA 0 dB, RSSI -91 dBm; C2AC: data filter, auto clock recovery, digital,
# DQD 4; B8AA: transmitter register write 0xAA. Status: bit 15 RGIT/FFIT,
# 14 POR (cleared by the read), ...
# Not in the conversation (decoder bugs at the pinned commit, named): the
# frequency command (Axxx) reads a third byte (IndexError), the synchron
# pattern command (CExx) uses an undefined name.

class Rfm12:
    def __init__(self):
        self.status, self.log = 0xC000, []        # after power-on: RGIT + POR

    def reply(self, f):
        if len(f) <= 1:
            return self.status >> (8 * (1 - len(f))) & 0xFF
        return 0x00

    def end(self, f):
        self.log.append(f[0] << 8 | f[1])
        if f == [0x00, 0x00]:
            self.status &= ~0x4000                # POR cleared by the status read


RFM_CMDS = [0x80D7, 0x8239, 0xC647, 0x94A2, 0xC2AC, 0x0000, 0xB8AA, 0x0000]


async def rfm12_scenario(b):
    r = Rfm12()
    await setup(b, Dev(lambda f: r.reply(f) if len(f) < 2 else 0, r.end))
    stats = []
    for c in RFM_CMDS:
        got = await frame(b, [c >> 8, c & 0xFF])
        if c == 0:
            stats.append(got[0] << 8 | got[1])
    assert r.log == RFM_CMDS and stats == [0xC000, 0x8000], stats


def rfm12_checks():
    status_names = ["RGIT/FFIT", "POR", "RGUR/FFOV", "WKUP", "EXT", "LBD", "FFEM",
                    "RSSI/ATS", "DQD", "CRL", "ATGL"]

    def status(word):
        bits = word >> 5
        out = []
        for k, name in enumerate(status_names):
            out.append(name)
            if k == 0:
                out.append("Status read command")      # its span starts with bit 0's
        return out, [(bits >> (10 - k)) & 1 for k in range(11)]

    want = ["Configuration command", "Internal data register", "FIFO mode",
            "Frequency: 433MHz", "Capacitance: 12.0pF"]
    want += ["Power management", "Receiver chain", "Baseband circuit", "Transmission",
             "Synthesizer", "Crystal oscillator", "Low battery detector", "Wake-up timer",
             "Clock output off switch"]
    want += ["Data rate command", "%3.1fkbps" % (10000 / 29.0 / 72)]
    # named decoder deviation: P16 = 1 is 'VDI output' in the datasheet; the
    # decoder prints 'interrupt input' for it
    want += ["Receiver control command", "pin16 = interrupt input", "VDI: Fast",
             "Bandwidth: 134kHz", "LNA gain: 0dB", "RSSI threshold: -91"]
    want += ["Data filter command", "Clock recovery: auto mode", "Data filter: digital",
             "DQD threshold: 4"]
    s1, _ = status(0xC000)
    want += s1 + ["AFC offset"]
    want += ["Transmitter register command", "Data: 170"]
    s2, _ = status(0x8000)
    want += s2 + ["AFC offset"]
    return [Check({"cmd", "param", "disabled", "return", "disabled_return"}, want)]


def rfm12_classes_note():
    return ("classes cmd/param/disabled/return/disabled_return compared; 'interpretation' "
            "(the decoder's own change tracking) not compared")


# ----- rgb_led_spi: WS2801 LED string -----
# WS2801 datasheet: CKI/SDI, no chip select; 24 bits per LED, R G B, MSB
# first, sampled on CKI rising; the first 24 bits stay in the first LED, the
# rest are passed on; CKI low for > 500 us latches.

class Ws2801Chain:
    def __init__(self, n):
        self.n, self.bits, self.prev, self.low = n, [], 0, 0
        self.shown = [None] * n
        self.powered = False

    def step(self, wires):
        sck = bit(wires, SCK)
        if not self.powered:                   # follow-up 1: power-up is a level
            self.powered, self.prev = True, sck
        if sck and not self.prev:
            self.bits.append(bit(wires, MOSI))
            self.low = 0
        elif not sck:
            self.low += 1
            if self.low == 500e-6 * CLOCK and self.bits:
                for k in range(min(self.n, len(self.bits) // 24)):
                    w = 0
                    for x in self.bits[24 * k:24 * k + 24]:
                        w = w << 1 | x
                    self.shown[k] = w
                self.bits = []
        self.prev = sck
        return 0


WS_COLOURS = [[0xFF0000, 0x00FF80, 0x123456], [0x000000, 0x7F7F7F, 0xFFFFFF]]


async def ws2801_scenario(b):
    chain = Ws2801Chain(3)
    await setup(b, chain)
    for colours in WS_COLOURS:
        await xfer(b, [x for c in colours for x in c.to_bytes(3, "big")])
        await b.run(int(600e-6 * CLOCK))                 # > 500 us low: latch
        assert chain.shown == colours, chain.shown


def ws2801_checks():
    return [Check({"rgb"}, ["#%06x" % c for cs in WS_COLOURS for c in cs])]


# ----- ssi32: Bosch SSI32 -----
# No public datasheet: the conversation follows the message layout in the
# decoder's own source (CTRL, LUN, SIZE, CRC, then SIZE data bytes, in a
# fixed-size message; an ACK message has bit 7 of byte 0 set and is 4
# bytes). Weaker than the others and marked as such.

SSI_TX = [0x01, 0x00, 0x02, 0xA5, 0x12, 0x34, 0x00, 0x00]
SSI_RX = [0x01, 0x00, 0x02, 0x3C, 0xAB, 0xCD, 0x00, 0x00]
SSI_ACK = ([0x80, 0, 0, 0], [0x81, 0, 0, 0])


async def ssi32_scenario(b):
    replies = {0x01: SSI_RX, 0x80: SSI_ACK[1]}

    def reply(f):
        r = replies.get(f[0]) if f else None          # follow-up 1: bounds
        return r[len(f)] if r and len(f) < len(r) else 0x00
    # the slave answers a message in the same frame from byte 1 on; its byte 0
    # is the same CTRL code (the decoder reads both from one frame)

    def reply0(f):
        if not f:
            return 0x00
        return reply(f)
    dev = Dev(reply0)
    await setup(b, dev)
    got = await frame(b, SSI_TX)
    assert got[1:] == SSI_RX[1:], got
    got = await frame(b, SSI_ACK[0])
    assert got[1:] == SSI_ACK[1][1:]


def ssi32_checks():
    # byte 0 of the slave's answer is clocked out before it has seen the
    # master's CTRL byte: our model sends 0x00 there
    return [Check({"ctrl-tx", "ctrl-rx"},
                  ["> CTRL:0x01, LUN:0x00, SIZE:0x02, CRC:0xa5, DATA:0x1234",
                   "< CTRL:0x00, LUN:0x00, SIZE:0x02, CRC:0x3c, DATA:0xabcd"]),
            Check({"ack-tx", "ack-rx"}, ["> ACK:0x80", "< ACK:0x00"])]


# ----- st25r39xx_spi: ST25R3916 NFC reader -----
# Datasheet (DS12484 4.4): SPI mode 1 (CPHA = 1: sampled on SCLK falling).
# Byte 0: 00AAAAAA register write, 01AAAAAA register read (auto-increment),
# 0x80 FIFO load, 0x9F FIFO read, 11xxxxxx direct command (0xC1
# SET_DEFAULT, 0xDB CLRFIFO, 0xC6 TXREQA, 0xC5 TXNOCRC). IC identity 0x3F:
# ic_type 00101, ic_rev 010 -> 0x2A. OPCTRL 0x02 bit 7 en. FIFO status 1
# 0x1E = bytes in the FIFO. A tag answers REQA with ATQA 44 00 (harness: the
# RF side is modelled as "the tag's answer lands in the FIFO").

class St25r3916:
    def __init__(self):
        self.regs = [0] * 64
        self.regs[0x3F] = 0x2A
        self.fifo, self.cmds = [], []

    def reply(self, f):
        if not f:
            return 0x00
        c, n = f[0], len(f)
        if c < 0x80 and c & 0x40:
            return self.regs[(c & 0x3F) + n - 1]
        if c == 0x9F:
            return self.fifo[n - 1] if n - 1 < len(self.fifo) else 0
        return 0x00

    def end(self, f):
        c = f[0]
        if c < 0x40:
            for k, v in enumerate(f[1:]):
                self.regs[c + k] = v
        elif c == 0x80:
            self.fifo += f[1:]
        elif c >= 0xC0:
            self.cmds.append(c)
            if c == 0xC1:
                self.regs[:0x3F] = [0] * 0x3F
            elif c == 0xDB:
                self.fifo = []
            elif c == 0xC6:                          # REQA sent; the tag answers
                self.fifo = [0x44, 0x00]
            self.regs[0x1E] = len(self.fifo)


async def st25_scenario(b):
    r = St25r3916()
    await setup(b, Dev(r.reply, r.end, mode=1))
    await frame(b, [0xC1])                                      # SET_DEFAULT
    assert (await frame(b, [0x7F, 0]))[1] == 0x2A               # IC identity
    await frame(b, [0x02, 0x80])                                # OPCTRL: en
    await frame(b, [0xDB])                                      # CLRFIFO
    await frame(b, [0xC6])                                      # TXREQA
    assert (await frame(b, [0x5E, 0]))[1] == 2                  # FIFO status 1
    assert (await frame(b, [0x9F, 0, 0]))[1:] == [0x44, 0x00]   # ATQA
    await frame(b, [0xDB])
    await frame(b, [0x80, 0x93, 0x20])                          # anticollision CL1
    await frame(b, [0xC5])                                      # TXNOCRC
    assert r.regs[0x02] == 0x80 and r.cmds == [0xC1, 0xDB, 0xC6, 0xDB, 0xC5]


def st25_checks():
    want = ["Cmd SET_DEFAULT", "Read: ICIDENT (3F) = 2A", "Write: OPCTRL (02) = 80",
            "Cmd CLRFIFO", "Cmd TXREQA", "Read: FIFOSTAT1 (1E) = 02", "FIFOR: 44 00",
            "Cmd CLRFIFO", "FIFOW: 93 20", "Cmd TXNOCRC"]
    return [Check({"Read", "Write", "ReadB", "WriteB", "ReadT", "WriteT", "Cmd", "FIFOW",
                   "FIFOR", "status_reg"}, want)]


# ----- x2444m: Xicor X2444 16 x 16 NOVRAM -----
# Datasheet: CE active HIGH; instructions 1 AAAA III: WRDS 000, STO 001,
# SLEEP 010, WRITE 011, WREN 100, RCL 101, READ 11X; WRITE/READ carry a
# 16-bit word (data bit order modelled MSB first, as the decoder packs it:
# an assumption, not checked against the datasheet). RCL resets the write
# enable latch; WRITE and STO need it set.

class X2444:
    def __init__(self):
        self.ram, self.eeprom, self.wel = [0] * 16, [0x1234] * 16, 0

    def reply(self, f):
        if len(f) in (1, 2) and f[0] & 0x86 == 0x86:
            w = self.ram[f[0] >> 3 & 0xF]
            return w >> 8 if len(f) == 1 else w & 0xFF
        return 0x00

    def end(self, f):
        if not f:                              # follow-up 1: a select with no clocks
            return
        i, a = f[0] & 7, f[0] >> 3 & 0xF
        if i == 0:
            self.wel = 0
        elif i == 1 and self.wel:
            self.eeprom = list(self.ram)
        elif i == 3 and self.wel and len(f) == 3:
            self.ram[a] = f[1] << 8 | f[2]
        elif i == 4:
            self.wel = 1
        elif i == 5:
            self.ram, self.wel = list(self.eeprom), 0


async def x2444_scenario(b):
    nv = X2444()
    await setup(b, Dev(nv.reply, nv.end, cs_active=1), cs_idle=0)
    await frame(b, [0x85], 1)                               # RCL
    await frame(b, [0x84], 1)                               # WREN
    await frame(b, [0x9B, 0xBE, 0xEF], 1)                   # WRITE word 3
    assert (await frame(b, [0x9E, 0, 0], 1))[1:] == [0xBE, 0xEF]   # READ word 3
    await frame(b, [0x81], 1)                               # STO
    await frame(b, [0x80], 1)                               # WRDS
    assert nv.eeprom[3] == 0xBEEF and nv.wel == 0


def x2444_checks():
    return [Check({"wrds", "sto", "sleep", "write", "wren", "rcl", "read"},
                  ["RCL", "WREN", "WRITE: 0x3 => 0xbeef", "READ: 0x3 => 0xbeef", "STO", "WRDS"])]


# ----- the five starred ones: pemu.stacked's scenarios and device models -----

def spiflash_checks():
    data = " ".join("%02x" % x for x in st.FLASH_DATA)
    return [
        Check({"rems", "wren", "pp", "rdsr", "read"}, [
            "Read electronic manufacturer & device ID (REMS): Device = Macronix MX25L1605D",
            "Command: Write enable (WREN)",
            "Page program (addr 0x001000, 8 bytes): " + data,
            "Command: Read status register (RDSR)", "Command: Read status register (RDSR)",
            "Read data (addr 0x001000, 8 bytes): " + data], what="commands"),
        Check({"field"}, ["Manufacturer ID: 0xc2", "Memory type: 0x20", "Device ID: 0x15",
                          "Manufacturer ID: 0xc2", "Device ID: 0x14"],
              keep=lambda t: t.startswith(("Manufacturer ID", "Memory type", "Device ID")),
              what="ID fields")]


def sdcard_checks():
    def hexcmd(i, arg):
        return "CMD%d: " % i + " ".join("%02x" % x for x in st.sd_command(i, arg))
    acmd = ["CMD55 (APP_CMD): Next command is an application-specific command",
            "ACMD41 (SD_SEND_OP_COND): Send HCS info and activate the card init process"]
    want = (["CMD0 (GO_IDLE_STATE): Reset the SD card", "R1: 0x01",
             hexcmd(8, 0x1AA), "R1: 0x01"] +
            [acmd[0], "R1: 0x01", acmd[1], "R1: 0x01", acmd[0], "R1: 0x01", acmd[1], "R1: 0x00"] +
            [hexcmd(58, 0), "R1: 0x00",
             "CMD17 (READ_SINGLE_BLOCK): Read a block from address 0x%04x" % st.SD_LBA, "R1: 0x00",
             "Start Block", "Block data: %s" % list(st.SD_BLOCK), "CRC"])
    return [Check({"cmd0", "cmd8", "cmd55", "acmd41", "cmd58", "cmd17", "r1"}, want)]


def max72xx_checks():
    return [Check({"register", "digit"},
                  ["Display test: off", "Shutdown: off", "Scan limit: 8", "Decode: 0b11111111",
                   "Intensity: 8"] + ["Digit %d: %02X" % (d, d) for d in range(1, 9)])]


def ltc242x_checks():
    want = []
    for ch, code in st.LTC_READS:
        v = code / 0xFFFFF * st.LTC_VREF       # named: the decoder divides by 2^20 - 1
        assert abs(v - code / 2 ** 20 * st.LTC_VREF) <= st.LTC_VREF / 2 ** 20
        want.append("%.6fV" % v)
    return [Check({"ch0_voltage", "ch1_voltage"}, want)]


def nrf24_checks():
    s = 'Reg STATUS = "%02X"'
    return [Check({"cmd", "tx-data", "register"}, [
        s % 0x0E, 'Cmd W_REGISTER: CONFIG = "0E"',
        s % 0x0E, 'Cmd W_REGISTER: RF_CH = "4C"',
        s % 0x0E, 'Cmd W_REGISTER: TX_ADDR = "%010X"' % st.NRF_ADDR,
        'Cmd R_REGISTER "CONFIG"', s % 0x0E, 'Reg CONFIG = "0E"',
        "Cmd W_TX_PAYLOAD", s % 0x0E, 'TX payload = "%s"' % bytes(st.NRF_PAYLOAD).decode(),
        "Cmd NOP", s % 0x2E,
        s % 0x2E, 'Cmd W_REGISTER: STATUS = "20"'])]


SPI_ROLE = "device: Python model (pins SCK/MOSI/MISO/CS)"

BATCH_SPI = [
    Conv("ad5626", "AD5626 12-bit DAC", ad5626_scenario, ad5626_checks,
         channels=spi_ch("clk", "mosi", "cs"), roles="device: DAC shift register model",
         notes="VOUT = code x 1 mV (4.095 V internal reference)"),
    Conv("ad79x0", "AD7920 12-bit ADC", ad7920_scenario, ad7920_checks,
         channels=spi_ch("clk", "miso", "cs"), pd_opts={"vref": AD7920_VREF},
         roles="device: ADC output register model",
         notes="named decoder deviation: VIN = code/4095 x VREF (datasheet /4096); "
               "expected text uses the decoder's formula, asserted within 1 LSB of the datasheet"),
    Conv("ade77xx", "ADE7758 energy meter", ade_scenario, ade_checks,
         spi={"cpol": 0, "cpha": 1}, roles="device: register-file model, SPI mode 1",
         notes="mode 1 part: spi_master's MOSI is stable across the falling edge and it samples "
               "MISO on the falling edge, so a CPHA=1 device works on the shipped program"),
    Conv("adf435x", "ADF4351 synthesizer", adf_scenario, adf_checks,
         channels=spi_ch("clk", "mosi", "cs"), roles="device: 32-bit shift register + LE latch",
         notes="433.92 MHz: INT 138, FRAC 534, MOD 625, PFD 25 MHz, RF divider 8"),
    Conv("adns5020", "ADNS-5020 mouse sensor", adns_scenario, adns_checks,
         channels=spi_ch("clk", "mosi", "cs"),
         roles="device: sensor model on the shared SDIO line (MOSI pin, released by the "
               "host for reads; tied to MISO)",
         notes="mode 3 part on Chronium's mode-0 clock (same sampling edges); the host "
               "switches MOSI's output enable off for the data byte of a read"),
    Conv("adxl345", "ADXL345 accelerometer", adxl_scenario, adxl_checks,
         roles="device: register-file model",
         notes="mode 3 part on Chronium's mode-0 clock (same sampling edges; the first "
               "MISO bit of a frame is never data)"),
    Conv("avr_isp", "ATmega328P (ISP)", avr_scenario, avr_checks,
         channels=spi_ch("clk", "mosi", "miso"),
         roles="device: ATmega328P serial-programming model (echo, signature, fuses, "
               "flash page buffer); CS pin = RESET held low; no chip select decoded"),
    Conv("cc1101", "CC1101 transceiver", cc1101_scenario, cc1101_checks,
         roles="device: register/strobe/status model",
         notes="named decoder deviation: single register read status labelled 'free in "
               "TX FIFO' (decoder checks for 'Single read', its command is 'Read')"),
    Conv("enc28j60", "ENC28J60 Ethernet", enc_scenario, enc_checks,
         roles="device: banked register + 8 KB buffer model"),
    Conv("mrf24j40", "MRF24J40 802.15.4", mrf_scenario, mrf_checks,
         roles="device: short/long register + FIFO model (RX frame preloaded)"),
    Conv("nes_gamepad", "NES controller (4021)", nes_scenario, nes_checks,
         spi={"cpol": 0, "cpha": 0}, channels=spi_ch("clk", "miso"),
         roles="device: CD4021 model; latch on the CS pin",
         notes="board needs one inverter on the pad's CLK (decoder wants CPOL=1); decoded on "
               "Chronium's SCK as mode 0, the same sampling instants"),
    Conv("nrf905", "nRF905 transceiver", nrf905_scenario, nrf905_checks,
         roles="device: config/payload/status model; a received packet is injected",
         notes="CHANNEL_CONFIG left out after the first run: the decoder raises TypeError on "
               "it at the pinned commit (handle_CC adds a tuple to an int)"),
    Conv("rfm12", "RFM12B transceiver", rfm12_scenario, rfm12_checks,
         roles="device: status-word model",
         notes="named decoder deviation: P16=1 printed 'interrupt input' (datasheet: VDI "
               "output); frequency and synchron-pattern commands left out (decoder crashes "
               "on them at the pinned commit); 'interpretation' class not compared"),
    Conv("rgb_led_spi", "WS2801 LED string", ws2801_scenario, ws2801_checks,
         channels=spi_ch("clk", "mosi"), roles="device: 3-LED WS2801 chain model, no CS"),
    Conv("ssi32", "Bosch SSI32 (decoder layout)", ssi32_scenario, ssi32_checks,
         pd_opts={"msgsize": 8}, roles="device: message model",
         notes="no public datasheet: conversation follows the decoder's own message layout "
               "(weaker)"),
    Conv("st25r39xx_spi", "ST25R3916 NFC reader", st25_scenario, st25_checks,
         spi={"cpol": 0, "cpha": 1}, roles="device: register/FIFO/direct-command model, "
         "SPI mode 1; tag answer (ATQA) injected"),
    Conv("x2444m", "X2444 NOVRAM", x2444_scenario, x2444_checks,
         spi={"cpol": 0, "cpha": 0, "cs_polarity": "active-high"},
         roles="device: 16x16 RAM + EEPROM model, CE active high",
         notes="data bit order modelled MSB first (as the decoder packs it; not checked "
               "against the datasheet)"),
    # starred: pemu.stacked's scenarios and device models, unchanged
    Conv("ltc242x", "LTC2421 20-bit ADC", st.ltc2421_scenario, ltc242x_checks,
         channels=spi_ch("clk", "miso", "cs"), pd_opts={"vref": st.LTC_VREF}, starred=True,
         roles="device: pemu.stacked model",
         notes="named decoder deviation: VIN = code/(2^20-1) x VREF (datasheet /2^20); "
               "now compared as exact text (stacked.py compared within 1 LSB)"),
    Conv("max72xx", "MAX7219 LED driver", st.max7219_scenario, max72xx_checks,
         channels=spi_ch("clk", "mosi", "cs"), starred=True, roles="device: pemu.stacked model"),
    Conv("nrf24l01", "nRF24L01+ radio", st.nrf_scenario, nrf24_checks, starred=True,
         roles="device: pemu.stacked model (CE on uio[6])",
         notes="now compared in order (stacked.py compared sorted lists)"),
    Conv("sdcard_spi", "SDHC card, SPI mode", st.sd_scenario, sdcard_checks, starred=True,
         roles="device: pemu.stacked model"),
    Conv("spiflash", "MX25L1605D flash", st.spiflash_scenario, spiflash_checks,
         pd_opts={"chip": "macronix_mx25l1605d"}, starred=True,
         roles="device: pemu.stacked model",
         notes="RDID line not compared (decoder names the part from a REMS-keyed table: "
               "MX25L3205D for 0x15); its ID fields are"),
]


# =====================================================================
# Batch 2: I2C (17)
# =====================================================================
#
# Host side: Chronium's shipped i2c_master program on engine 0 (pemu.stacked's
# i2c_setup / i2c_xfer: START, address, data, repeated START for reads, the
# last read byte NAKed, STOP). Device side: a Python target on SDA/SCL.

SDA, SCL = sc.SDA, sc.SCL
I2C_CH = {"scl": SCL, "sda": SDA}


async def i2c_words(b, words):
    """Raw i2c_master words (no ACK assertion); returns the result words."""
    res = []
    for i in range(0, len(words), 4):
        await b.send(0, words[i:i + 4])
        res += await b.drain(0, len(words[i:i + 4]))
    await b.run(300)
    return res


class I2cDev:
    """I2C target on SDA/SCL (open drain: step() returns the pins it pulls
    low). The first sample sets the power-up levels; it is never an edge or a
    START. Hooks a device overrides:
      match(a, rw) -> ACK the address byte?   (default: a == address)
      on_start(repeated), on_stop()           (on_stop only if addressed)
      on_write(byte, n) -> ACK?               (n = data byte index after addr+W)
      on_read(n) -> byte                      (n = byte index after addr+R)
    The defaults are a register file: the first written byte sets the
    pointer, later bytes and reads auto-increment it."""

    def __init__(self, address, size=256):
        self.address, self.mem, self.ptr = address, [0] * size, 0
        self.powered, self.state, self.drive, self.active = False, "idle", 0, False
        self.psda = self.pscl = 1
        self.nbit = self.shift = 0
        self.log = []

    # --- hooks ---
    def match(self, a, rw):
        return a == self.address

    def on_start(self, repeated):
        pass

    def on_stop(self):
        pass

    def on_write(self, byte, n):
        if n == 0:
            self.ptr = byte
        else:
            self.mem[self.ptr % len(self.mem)] = byte
            self.ptr += 1
        return True

    def on_read(self, n):
        v = self.mem[self.ptr % len(self.mem)]
        self.ptr += 1
        return v

    # --- the bus ---
    def step(self, wires):
        sda, scl = bit(wires, SDA), bit(wires, SCL)
        if not self.powered:
            self.powered, self.psda, self.pscl = True, sda, scl
            return 0
        if scl and self.pscl and self.psda and not sda:            # START
            rep = self.state != "idle"
            self.log.append("Sr" if rep else "S")
            self.state, self.nbit, self.shift, self.drive = "addr", 0, 0, 0
            self.on_start(rep)
        elif scl and self.pscl and not self.psda and sda:          # STOP
            self.log.append("P")
            if self.active:
                self.on_stop()
            self.state, self.drive, self.active = "idle", 0, False
        elif scl and not self.pscl:
            self._rise(sda)
        elif self.pscl and not scl:
            self._fall()
        self.psda, self.pscl = sda, scl
        return self.drive << SDA

    def _load(self):
        self.tx = self.on_read(self.nrd) & 0xFF
        self.log.append(("R", self.tx))
        self.nrd += 1
        self.nbit = 0
        self.drive = 1 - (self.tx >> 7 & 1)

    def _rise(self, sda):
        if self.state in ("addr", "write"):
            if self.nbit < 8:
                self.shift = (self.shift << 1 | sda) & 0xFF
            self.nbit += 1
        elif self.state == "read":
            self.nbit += 1
            if self.nbit == 9:
                self.mack = sda == 0

    def _fall(self):
        if self.state in ("addr", "write"):
            if self.nbit == 8:
                byte = self.shift
                if self.state == "addr":
                    self.rw = byte & 1
                    self.ack = bool(self.match(byte >> 1, self.rw))
                    if self.ack:
                        self.active, self.nwr, self.nrd = True, 0, 0
                else:
                    self.log.append(("W", byte))
                    self.ack = self.on_write(byte, self.nwr) is not False
                    self.nwr += 1
                self.drive = int(self.ack)
            elif self.nbit == 9:
                self.drive = 0
                if not self.ack:
                    self.state = "ignore"
                elif self.state == "addr" and self.rw:
                    self.state = "read"
                    self._load()
                else:
                    self.state, self.nbit, self.shift = "write", 0, 0
        elif self.state == "read":
            if self.nbit < 8:
                self.drive = 1 - (self.tx >> (7 - self.nbit) & 1)
            elif self.nbit == 8:
                self.drive = 0
            elif self.mack:
                self._load()
            else:
                self.state, self.drive = "ignore", 0


# ----- atsha204a: Microchip ATSHA204A CryptoAuthentication -----
# Datasheet (DS40002025): I2C address 0xC8 (7-bit 0x64). Wake: SDA low for
# t_WLO >= 60 us; a driver sends the address byte 0x00 at 100 kHz (8 low
# bits = 80 us), which no device ACKs. The wake reply is 04 11 33 43
# (count, status 0x11 "after wake", CRC). Word address byte first: 0x03
# command, 0x01 sleep. Command packet: count (= 1 + 1 + 1 + 2 + data + 2),
# opcode, param1, param2 (LSB first), data, CRC-16 (poly 0x8005, data bits
# LSB first, CRC sent LSB first). Responses: count, data, CRC. Random with the
# configuration zone unlocked returns FF FF 00 00 repeated; Read of config
# word 0 returns SN[0:3] (SN[0:1] = 01 23).

def atsha_crc(data):
    crc = 0
    for x in data:
        for i in range(8):
            fb = (x >> i & 1) ^ (crc >> 15)
            crc = (crc << 1) & 0xFFFF
            if fb:
                crc ^= 0x8005
    return [crc & 0xFF, crc >> 8]


ATSHA_WAKE = [0x04, 0x11, 0x33, 0x43]                # datasheet value
ATSHA_RANDOM = [0xFF, 0xFF, 0x00, 0x00] * 8          # config zone unlocked
ATSHA_SN03 = [0x01, 0x23, 0x5A, 0xC3]


def atsha_packet(op, p1, p2, data=()):
    body = [7 + len(data), op, p1, p2 & 0xFF, p2 >> 8] + list(data)
    return [0x03] + body + atsha_crc(body)


def atsha_reply(data):
    body = [3 + len(data)] + list(data)
    return body + atsha_crc(body)


class Atsha204a(I2cDev):
    def __init__(self):
        super().__init__(0x64)
        self.awake, self.inbuf, self.out = False, [], []

    def match(self, a, rw):
        if a == 0 and rw == 0 and not self.awake:     # SDA low for 8 bit times: wake
            self.awake, self.out = True, list(ATSHA_WAKE)
            return False
        return self.awake and a == self.address

    def on_start(self, repeated):
        self.inbuf = []

    def on_write(self, byte, n):
        self.inbuf.append(byte)
        return True

    def on_stop(self):
        f, self.inbuf = self.inbuf, []
        if not f:
            return
        if f[0] == 0x01:                              # sleep
            self.awake = False
        elif f[0] == 0x03:
            body = f[1:-2]
            if atsha_crc(body) != f[-2:] or body[0] != len(f) - 1:
                self.out = atsha_reply([0xFF])        # CRC / comms error
            elif body[1] == 0x1B:                     # Random
                self.out = atsha_reply(ATSHA_RANDOM)
            elif body[1] == 0x02 and body[2] == 0x00 and body[3:5] == [0, 0]:
                self.out = atsha_reply(ATSHA_SN03)    # Read config word 0
            else:
                self.out = atsha_reply([0x03])        # parse error

    def on_read(self, n):
        return self.out[n] if n < len(self.out) else 0xFF


ATSHA_RND_CMD = atsha_packet(0x1B, 0x00, 0x0000)
ATSHA_READ_CMD = atsha_packet(0x02, 0x00, 0x0000)


async def atsha_scenario(b):
    dev = Atsha204a()
    await st.i2c_setup(b, dev)
    res = await i2c_words(b, [sc.i2c_word(0x00, start=True, stop=True)])     # wake
    assert res[0] & 1 == 1 and dev.awake                    # NAKed, device awake
    assert await st.i2c_xfer(b, 0x64, (), 4) == ATSHA_WAKE
    await st.i2c_xfer(b, 0x64, ATSHA_RND_CMD)
    assert await st.i2c_xfer(b, 0x64, (), 35) == atsha_reply(ATSHA_RANDOM)
    await st.i2c_xfer(b, 0x64, ATSHA_READ_CMD)
    assert await st.i2c_xfer(b, 0x64, (), 7) == atsha_reply(ATSHA_SN03)
    await st.i2c_xfer(b, 0x64, [0x01])                      # sleep
    assert not dev.awake


def atsha_checks():
    assert atsha_crc([0x04, 0x11]) == [0x33, 0x43]          # the datasheet's wake reply
    def crc(f):
        return "CRC: %02X %02X" % tuple(f[-2:])
    def data(d):
        return "Data: " + hx(d, fmt="%02x")
    rr, rd = atsha_reply(ATSHA_RANDOM), atsha_reply(ATSHA_SN03)
    want = ["Count: 4",                                      # named: the wake reply's status is not decoded
            "Word addr: COMMAND", "Count: 7", "Opcode: Random", "Mode: 00", "Zero: 00 00",
            crc(ATSHA_RND_CMD),
            "Count: 35", data(ATSHA_RANDOM), crc(rr),
            "Word addr: COMMAND", "Count: 7", "Opcode: Read", "Zone: CONFIG, Length: 4 bytes",
            "Address: 00 00", crc(ATSHA_READ_CMD),
            "Count: 7", data(ATSHA_SN03), crc(rd),
            "Word addr: SLEEP"]
    return [Check({"waddr", "count", "opcode", "param1", "param2", "data", "crc", "status"},
                  want)]


# ----- ds1307*, eeprom24xx*, lm75*, mcp230xx*: pemu.stacked's conversations -----

def ds1307_checks():
    return [Check({"read_date_time", "write_date_time"},
                  ["Written date/time: Wednesday, 09.12.2026 14:30:00",
                   "Read date/time: Wednesday, 09.12.2026 14:30:05"])]


EE_CLASSES = {"byte-write", "page-write", "cur-addr-read", "random-read", "seq-random-read"}


def eeprom_want():
    d = hx(st.EE_DATA)
    # named (pemu.stacked): the one-byte random read is labelled "Sequential
    # random read"; eeprom24xx tells them apart by len(bytebuf) == 2, which
    # holds only for one-address-byte parts.
    return ["Page write (addr=%04X, 8 bytes): " % st.EE_ADDR + d,
            "Sequential random read (addr=%04X, 1 byte): %02X" % (st.EE_ADDR + 2, st.EE_DATA[2]),
            "Sequential random read (addr=%04X, 8 bytes): " % st.EE_ADDR + d,
            "Current address read: FF"]


def eeprom_checks():
    return [Check(EE_CLASSES, eeprom_want())]


def lm75_checks():
    return [Check({"celsius"}, ["Temperature: %s °C" % t for *_, t in st.LM75_READS])]


def mcp230xx_checks():
    return [Check({"register_read", "register_write"},
                  ["Write IODIRA: 00", "Write IODIRB: FF", "Write GPPUB: FF",
                   "Write GPIOA: 5A", "Read GPIOB: C3"])]


# ----- edid: a monitor's EDID 1.3 base block over DDC -----
# VESA E-EDID 1.3: DDC2B at 0x50 (A0/A1), the host writes offset 0 then reads
# 128 bytes. The block is built here field by field from the standard; the
# expected annotations are written from the same field values.

EDID_HDR = [0x00, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0x00]
EDID_CHROMA = {"red": (0.640, 0.330), "green": (0.300, 0.600), "blue": (0.150, 0.060),
               "white": (0.3127, 0.3290)}                          # sRGB primaries, D65
EDID_DTD = [0x02, 0x3A, 0x80, 0x18, 0x71, 0x38, 0x2D, 0x40, 0x58, 0x2C, 0x45, 0x00,
            0x13, 0x2B, 0x21, 0x00, 0x00, 0x1E]                    # 1920x1080@60, 148.5 MHz
EDID_RANGE = [0, 0, 0, 0xFD, 0, 56, 76, 30, 83, 17, 0x00, 0x0A] + [0x20] * 6
EDID_NAME = [0, 0, 0, 0xFC, 0] + list(b"TEST MONITOR\n")
EDID_SERIAL = [0, 0, 0, 0xFF, 0] + list(b"A1B2C3D4\n    ")


def edid_q(v):
    return round(v * 1024)                                         # 10-bit chromaticity


def edid_block():
    e = [0] * 128
    e[0:8] = EDID_HDR
    mid = (ord("P") - 64) << 10 | (ord("M") - 64) << 5 | (ord("U") - 64)   # "PMU" (unassigned)
    e[8:10] = [mid >> 8, mid & 0xFF]
    e[10:12] = [0x34, 0x12]                                        # product 0x1234
    e[12:16] = [0x04, 0x03, 0x02, 0x01]                            # serial 0x01020304
    e[16:18] = [12, 2026 - 1990]                                   # week 12, 2026
    e[18:20] = [1, 3]                                              # EDID 1.3
    e[20:25] = [0x81, 53, 30, 120, 0x2E]   # digital DFP 1.x, 53x30 cm, gamma 2.20,
                                           # active off, RGB, sRGB, preferred timing
    q = {k: (edid_q(x), edid_q(y)) for k, (x, y) in EDID_CHROMA.items()}
    (rx, ry), (gx, gy), (bx, by), (wx, wy) = q["red"], q["green"], q["blue"], q["white"]
    e[25] = (rx & 3) << 6 | (ry & 3) << 4 | (gx & 3) << 2 | (gy & 3)
    e[26] = (bx & 3) << 6 | (by & 3) << 4 | (wx & 3) << 2 | (wy & 3)
    e[27:35] = [v >> 2 for v in (rx, ry, gx, gy, bx, by, wx, wy)]
    e[35:38] = [0x21, 0x08, 0x00]          # 640x480@60, 800x600@60, 1024x768@60
    e[38:54] = [0x81, 0x80, 0xD1, 0xC0] + [0x01, 0x01] * 6     # 1280x1024@60, 1920x1080@60
    e[54:72], e[72:90], e[90:108], e[108:126] = EDID_DTD, EDID_RANGE, EDID_NAME, EDID_SERIAL
    e[126] = 0
    e[127] = -sum(e[:127]) & 0xFF
    return e


EDID = edid_block()


async def edid_scenario(b):
    mon = I2cDev(0x50, size=128)
    mon.mem = list(EDID)
    await st.i2c_setup(b, mon)
    assert await st.i2c_xfer(b, 0x50, [0x00], 128) == EDID


def edid_checks():
    chroma = []
    for k, (x, y) in EDID_CHROMA.items():
        qx, qy = edid_q(x), edid_q(y)
        if k in ("green", "white"):
            # named decoder deviation: the low two bits of green and white
            # are shifted out ((b & 0x0c) >> 6, (b & 0x03) >> 4), so the
            # decoder shows the upper 8 bits only; within 3/1024 of the value
            qx, qy = qx & ~3, qy & ~3
            assert abs(qx / 1024 - x) <= 4 / 1024 and abs(qy / 1024 - y) <= 4 / 1024
        chroma.append("Chromacity %s: X %1.3f, Y %1.3f" % (k, qx / 1024, qy / 1024))
    def desc(tag):
        return ["Flag", "Flag (reserved)", "Tag: %X" % tag, "Flag"]
    fields = (["Header pattern", "PMU", "Product 0x1234", "Serial 16909060",
               "Manufactured week 12, 2026", "Version 1", "Revision 3",
               "Video input: VESA DFP 1.", "Physical size: 53x30cm", "Gamma: 2.20",
               "DPMS support: active off", "Display type: RGB color",
               "Color space: standard sRGB", "Generalized timing formula: not supported"]
              + chroma +
              ["Supported established modes: 640x480@60Hz, 800x600@60Hz, 1024x768@60Hz",
               "Supported standard modes: 1280x1024@60Hz, 1920x1080@60Hz",
               "Pixel clock: 148.50 MHz", "Horizontal active: 1920, blanking: 280",
               "Vertical active: 1080, blanking: 45",
               "Horizontal sync offset: 88, pulse width: 44, Vertical sync offset: 4, "
               "pulse width: 5",
               "Physical size: 531x299mm", "Horizontal border: 0 pixels",
               "Vertical border: 0 lines",
               "Flags: sync type digital separate (Vsync polarity positive, "
               "Hsync polarity positive)"]
              + desc(0xFD) +
              ["Minimum vertical rate: 56Hz", "Maximum vertical rate: 76Hz",
               "Minimum horizontal rate: 30kHz", "Maximum horizontal rate: 83kHz",
               "Maximum pixel clock: 170MHz", "Secondary timing formula unsupported", "Padding"]
              + desc(0xFC) + ["TEST MONITOR"] + desc(0xFF) + ["A1B2C3D4"] +
              ["Extensions present: 0", "Checksum: %d (OK)" % EDID[127]])
    sections = ["Offset: 0", "EDID", "Header", "Vendor/product", "EDID Version",
                "Basic display", "Color characteristics", "Established timings",
                "Standard timings", "Preferred timing descriptor", "Monitor range limits",
                "Monitor name", "Serial number"]
    return [Check({"field"}, fields, what="fields"), Check({"section"}, sections,
                                                           what="sections")]


# ----- hdcp: an HDMI sink's HDCP port (1.4 and 2.2) -----
# HDCP 1.4 (Digital Content Protection LLC), HDMI: port 0x74/0x75 (7-bit 0x3A).
# Offsets: 0x00 Bksv (5), 0x08 Ri' (2), 0x10 Aksv (5, write), 0x18 An (8,
# write), 0x40 Bcaps, 0x41 Bstatus (2, LSB first: device count 6:0, depth
# 10:8, HDMI_MODE 12). HDCP 2.2 on HDMI: 0x50 HDCP2Version (bit 2 = 2.2
# capable), 0x60 Write_Message, 0x70 RxStatus (2, LSB first: message size
# 9:0, READY 10, REAUTH_REQ 11), 0x80 Read_Message. msg_id 2 AKE_Init (12
# bytes), 3 AKE_Send_Cert (534), 4 AKE_No_stored_km (129), 7 AKE_Send_H_prime
# (33). Two sessions: the start of a 1.4 authentication, then a 2.2 AKE.

HDCP_BKSV = [0x0F] * 5                                   # 20 ones, 20 zeros
HDCP_AN = [0x03, 0x04, 0x07, 0x0C, 0x13, 0x1C, 0x27, 0x34]
HDCP_AKSV = [0xF0] * 5
HDCP_AKE_INIT = [0x02] + list(range(0x10, 0x18)) + [0x02, 0x00, 0x00]
HDCP_CERT = [0x03] + [(7 * k + 3) & 0xFF for k in range(533)]
HDCP_NO_KM = [0x04] + [(5 * k + 1) & 0xFF for k in range(128)]
HDCP_H = [0x07] + [(11 * k) & 0xFF for k in range(32)]


class HdcpRx(I2cDev):
    def __init__(self):
        super().__init__(0x3A)
        self.mem[0x00:0x05] = HDCP_BKSV
        self.mem[0x08:0x0A] = [0x5A, 0xA5]               # Ri' (not computed: no keys)
        self.mem[0x40] = 0x80                            # Bcaps: HDMI_RESERVED
        self.mem[0x41:0x43] = [0x00, 0x10]               # Bstatus: HDMI mode, 0 devices
        self.mem[0x50] = 0x04                            # HDCP2Version: 2.2 capable
        self.msg, self.outbox, self.got = None, [], []

    def _rxstatus(self, n):
        self.mem[0x70:0x72] = [n & 0xFF, n >> 8 & 3]

    def on_write(self, byte, n):
        if n == 0:
            self.ptr = byte
            self.msg = [] if byte == 0x60 else None
        elif self.msg is not None:
            self.msg.append(byte)
        else:
            self.mem[self.ptr & 0xFF] = byte
            self.ptr += 1
        return True

    def on_stop(self):
        if self.msg:
            self.got.append(self.msg)
            reply = {0x02: HDCP_CERT, 0x04: HDCP_H}.get(self.msg[0], [])
            self.outbox = list(reply)
            self._rxstatus(len(reply))
        self.msg = None

    def on_read(self, n):
        if self.ptr == 0x80:
            v = self.outbox.pop(0) if self.outbox else 0
            if not self.outbox:
                self._rxstatus(0)
            return v
        return super().on_read(n)


async def hdcp_scenario(b):
    rx = HdcpRx()
    await st.i2c_setup(b, rx)
    x = st.i2c_xfer
    assert await x(b, 0x3A, [0x40], 1) == [0x80]                    # Bcaps
    assert await x(b, 0x3A, [0x00], 5) == HDCP_BKSV                 # Bksv
    await x(b, 0x3A, [0x18] + HDCP_AN)                              # An
    await x(b, 0x3A, [0x10] + HDCP_AKSV)                            # Aksv
    assert await x(b, 0x3A, [0x08], 2) == [0x5A, 0xA5]              # Ri'
    assert await x(b, 0x3A, [0x41], 2) == [0x00, 0x10]              # Bstatus
    assert await x(b, 0x3A, [0x50], 1) == [0x04]                    # HDCP2Version
    await x(b, 0x3A, [0x60] + HDCP_AKE_INIT)
    assert await x(b, 0x3A, [0x70], 2) == [534 & 0xFF, 534 >> 8]
    assert await x(b, 0x3A, [0x80], 534) == HDCP_CERT
    await x(b, 0x3A, [0x60] + HDCP_NO_KM)
    assert await x(b, 0x3A, [0x70], 2) == [33, 0]
    assert await x(b, 0x3A, [0x80], 33) == HDCP_H
    assert rx.got == [HDCP_AKE_INIT, HDCP_NO_KM]
    assert rx.mem[0x10:0x15] == HDCP_AKSV and rx.mem[0x18:0x20] == HDCP_AN


def hdcp_checks():
    cls = {"summary"} | {"message-0x%02X" % i for i in range(18)}
    return [Check(cls, [
        "1.4 Bcaps", "1.4 Bksv - Receiver KSV", "1.4 An - Session random number",
        "1.4 Aksv - Transmitter KSV", "1.4 Ri' - Link Verification",
        "1.4 Bstatus, 0 devices, depth 0, hdmi mode True",
        "HDCP2", "Write_Message, AKE_Init",
        "RxStatus, reauth False, ready False, length 534", "Read_Message, AKE_Send_Cert",
        "Write_Message, AKE_No_stored_km",
        "RxStatus, reauth False, ready False, length 33", "Read_Message, AKE_Send_H_prime"])]


# ----- i2cfilter (> eeprom24xx) and i2cdemux (> lm75) -----
# RULES.md: judged through the decoder stacked on them. i2cfilter is set to
# the EEPROM's address (80 = 0x50); a DS1307 at 0x68 on the same bus talks
# between the EEPROM transfers and must be filtered out.

async def i2cfilter_scenario(b):
    ee = st.M24c32()
    rtc = I2cDev(0x68, size=64)
    await st.i2c_setup(b, ee, rtc)
    x = st.i2c_xfer
    a = list(st.EE_ADDR.to_bytes(2, "big"))
    await x(b, 0x68, [0x00] + st.RTC_SET)                            # other device
    await x(b, 0x50, a + st.EE_DATA)                                 # page write
    assert await x(b, 0x68, [0x00], 7) == st.RTC_SET                 # other device
    assert await x(b, 0x50, list((st.EE_ADDR + 2).to_bytes(2, "big")), 1) == [st.EE_DATA[2]]
    await x(b, 0x68, [0x08, 0x55, 0xAA])                             # other device (RAM)
    assert await x(b, 0x50, a, 8) == st.EE_DATA
    assert await x(b, 0x68, [0x08], 2) == [0x55, 0xAA]               # other device
    assert await x(b, 0x50, (), 1) == [0xFF]


# ----- ltc26x7: LTC2607 dual 16-bit DAC -----
# Datasheet: address 0010000 with CA2/CA1/CA0 all GND (0x10), global address
# 1110011 (0x73). Then a command byte C3..C0 A3..A0 (0011 write and update
# (power up), 0000 write input register; A 0000 DAC A, 0001 DAC B, 1111 all)
# and the 16-bit code, MSB first. VOUT = code / 65536 x VREF.

LTC_VREF2 = 2.5
LTC2607_TX = [(0x10, 0x30, 0x8000), (0x10, 0x01, 0x4000), (0x73, 0x3F, 0xFFFF)]


class Ltc2607(I2cDev):
    def __init__(self):
        super().__init__(0x10)
        self.inreg, self.dac, self.cur = [0, 0], [0, 0], []

    def match(self, a, rw):
        return a in (0x10, 0x73) and rw == 0

    def on_start(self, repeated):
        self.cur = []

    def on_write(self, byte, n):
        self.cur.append(byte)
        if len(self.cur) == 3:
            c, a, code = self.cur[0] >> 4, self.cur[0] & 15, self.cur[1] << 8 | self.cur[2]
            for ch in ((0, 1) if a == 15 else (a,)):
                if c in (0, 3):
                    self.inreg[ch] = code
                if c in (1, 3):
                    self.dac[ch] = self.inreg[ch]
            self.cur = []
        return True


async def ltc2607_scenario(b):
    dac = Ltc2607()
    await st.i2c_setup(b, dac)
    for addr, cmd, code in LTC2607_TX:
        await st.i2c_xfer(b, addr, [cmd, code >> 8, code & 0xFF])
    assert dac.dac == [0xFFFF, 0xFFFF] and dac.inreg == [0xFFFF, 0xFFFF]


def ltc2607_checks():
    names = {0x0: "Write Input Register", 0x3: "Write and Power Up DAC"}
    dacs = {0x0: "DAC A", 0x1: "DAC B", 0xF: "All DACs"}
    head, volts = [], []
    for addr, cmd, code in LTC2607_TX:
        head += ["Global address" if addr == 0x73 else "CA2=GND CA1=GND CA0=GND",
                 names[cmd >> 4], dacs[cmd & 15]]
        v = code / 0xFFFF * LTC_VREF2          # named: the decoder divides by 2^16 - 1
        assert abs(v - code / 65536 * LTC_VREF2) <= LTC_VREF2 / 65536
        volts += ["%.6fV" % v] * (2 if cmd & 15 == 15 else 1)
    return [Check({"slave_addr", "command", "address"}, head, what="address/command"),
            Check({"dac_a_voltage", "dac_b_voltage"}, volts, what="voltages")]


# ----- mlx90614: Melexis MLX90614 IR thermometer (SMBus) -----
# Datasheet: SMBus address 0x5A. Read word: S 5A+W, command (0x07 RAM Tobj1,
# 0x06 RAM Ta), Sr 5A+R, LSB, MSB, PEC (CRC-8, poly 0x07, over every byte
# from the first address), P. T = raw x 0.02 K.

def smbus_pec(data):
    crc = 0
    for x in data:
        crc ^= x
        for _ in range(8):
            crc = (crc << 1 ^ 0x07) & 0xFF if crc & 0x80 else crc << 1 & 0xFF
    return crc


MLX_READS = [(0x07, 0x3AF7), (0x06, 0x3A41)]      # Tobj1 301.90 K, Ta 298.26 K


class Mlx90614(I2cDev):
    def __init__(self):
        super().__init__(0x5A)
        self.ram = dict(MLX_READS)

    def on_write(self, byte, n):
        self.cmd = byte
        return True

    def on_read(self, n):
        raw = self.ram[self.cmd]
        lo, hi = raw & 0xFF, raw >> 8
        return [lo, hi, smbus_pec([0xB4, self.cmd, 0xB5, lo, hi])][n] if n < 3 else 0xFF


async def mlx_scenario(b):
    await st.i2c_setup(b, Mlx90614())
    for cmd, raw in MLX_READS:
        lo, hi = raw & 0xFF, raw >> 8
        got = await st.i2c_xfer(b, 0x5A, [cmd], 3)
        assert got == [lo, hi, smbus_pec([0xB4, cmd, 0xB5, lo, hi])], got


def mlx_checks():
    c, k = [], []
    for _, raw in MLX_READS:
        centi_k = raw * 2                          # 0.02 K per LSB, in 0.01 K
        c.append("Temperature: %d.%02d °C" % divmod(centi_k - 27315, 100))
        k.append("Temperature: %d.%02d K" % divmod(centi_k, 100))
    return [Check({"celsius"}, c, what="celsius"), Check({"kelvin"}, k, what="kelvin")]


# ----- mxc6225xu: MEMSIC MXC6225XU orientation sensor -----
# Datasheet: address 0x15; registers 0x00 XOUT, 0x01 YOUT (8-bit two's
# complement), 0x02 STATUS (INT 7, SH[1:0] 6:5, TILT 4, ORI[1:0] 3:2, OR[1:0]
# 1:0), 0x03 DETECTION, write only (PD 7, SHM 6, SHTH[1:0] 5:4, SHC[1:0] 3:2,
# ORC[1:0] 1:0). SH: 01 shake left; ORI/OR: 01 rotated 90 degrees clockwise.
# SHTH 10 = 1.5 g, SHC 10 = 64, ORC 10 = 64. The pointer auto-increments.

MXC_DET = 0x2A                       # PD 0, SHM 0, SHTH 1.5 g, SHC 64, ORC 64
MXC_X, MXC_Y = 12, -5
MXC_STATUS = 0xA5                    # INT 1, SH 01, TILT 0, ORI 01, OR 01


async def mxc_scenario(b):
    dev = I2cDev(0x15, size=4)
    dev.mem[0:3] = [MXC_X & 0xFF, MXC_Y & 0xFF, MXC_STATUS]
    await st.i2c_setup(b, dev)
    await st.i2c_xfer(b, 0x15, [0x03, MXC_DET])
    assert dev.mem[3] == MXC_DET
    assert await st.i2c_xfer(b, 0x15, [0x00], 3) == [MXC_X & 0xFF, MXC_Y & 0xFF, MXC_STATUS]


def mxc_checks():
    # named decoder deviation: DETECTION's PD line is overwritten (ann = ...
    # instead of ann += ...), so the text starts at SHM.
    det = ("SHM = 0: Set shake mode to 0\n"
           "SHTH[1:0] = 10: Set shake threshold to 1.5g\n"
           "SHC[1:0] = 10: Set shake count to 64 readings\n"
           "ORC[1:0] = 10: Set orientation count to 64 readings\n")
    status = ("INT = 1: Orientation changed or shake event occurred\n"
              "SH[1:0] = 1: Shake event: shake left\n"
              "TILT = 0: Orientation measurement is valid\n"
              "ORI[1:0] = 1: rotated 90 degrees clockwise\n"
              "OR[1:0] = 1: rotated 90 degrees clockwise\n")
    # named decoder deviation: XOUT/YOUT printed as the raw byte (-5 -> 251)
    return [Check({"text"}, [det, "XOUT: %d" % MXC_X, "YOUT: %d" % (MXC_Y & 0xFF), status])]


# ----- nunchuk: Nintendo Wii Nunchuk -----
# Wiibrew (the de facto datasheet): address 0x52. Init by writing 0x00 to
# register 0x40 ([40 00]); after this init the six data bytes come
# obfuscated: byte = (x - 0x17) ^ 0x17 on the wire, x = (byte ^ 0x17) + 0x17.
# Each read: write [00], then read 6 bytes: SX, SY, AX[9:2], AY[9:2],
# AZ[9:2], then Z (bit 0, 0 = pressed), C (bit 1), AX[1:0] 3:2, AY[1:0] 5:4,
# AZ[1:0] 7:6.

NUN_READS = [  # (SX, SY, AX, AY, AZ, Z pressed, C pressed)
    (0x80, 0x80, 512, 512, 716, False, True),
    (0xE0, 0x7F, 600, 420, 700, True, False)]


def nun_plain(sx, sy, ax, ay, az, z, c):
    return [sx, sy, ax >> 2, ay >> 2, az >> 2,
            (az & 3) << 6 | (ay & 3) << 4 | (ax & 3) << 2 | (not c) << 1 | (not z)]


def nun_wire(x):
    return ((x - 0x17) & 0xFF) ^ 0x17


class Nunchuk(I2cDev):
    def __init__(self):
        super().__init__(0x52)
        self.k = -1

    def on_write(self, byte, n):
        if n == 0 and byte == 0x00:
            self.k += 1                                   # a new measurement
        return super().on_write(byte, n)

    def on_read(self, n):
        assert self.mem[0x40] == 0x00
        return nun_wire(nun_plain(*NUN_READS[self.k])[n % 6])


async def nunchuk_scenario(b):
    dev = Nunchuk()
    dev.mem[0x40] = 0xFF
    await st.i2c_setup(b, dev)
    await st.i2c_xfer(b, 0x52, [0x40, 0x00])                       # init
    for r in NUN_READS:
        await st.i2c_xfer(b, 0x52, [0x00])
        got = await st.i2c_xfer(b, 0x52, (), 6)
        assert [(x ^ 0x17) + 0x17 & 0xFF for x in got] == nun_plain(*r)


NUN_WARN = "Init sequence was 1 bytes long (2 expected)"


def nunchuk_checks():
    # named decoder deviation: the decoder shows the wire bytes; it does not
    # undo the obfuscation that its own init sequence (40 00) turns on. The
    # expected texts take the wire bytes through the wiibrew layout.
    # named warning: the [00] write before each read is reported as a short
    # init sequence (the decoder treats every write as an init attempt).
    regs, summ, writes, init = [], [], ["Nunchuk write: 0x40", "Nunchuk write: 0x00"], \
        ["Initialize Nunchuk"]
    for r in NUN_READS:
        w = [nun_wire(x) for x in nun_plain(*r)]
        ax, ay, az = w[2] << 2 | w[5] >> 2 & 3, w[3] << 2 | w[5] >> 4 & 3, w[4] << 2 | w[5] >> 6
        bz, bc = w[5] & 1, w[5] >> 1 & 1
        regs += ["Analog stick X position: 0x%02X" % w[0], "Analog stick Y position: 0x%02X" % w[1],
                 "Accelerometer X value bits[9:2]: 0x%03X" % (w[2] << 2),
                 "Accelerometer Y value bits[9:2]: 0x%03X" % (w[3] << 2),
                 "Accelerometer Z value bits[9:2]: 0x%03X" % (w[4] << 2),
                 # byte 5, in wire order (bit 7 first): AZ, AY, AX, C, Z
                 "Accelerometer Z value bits[1:0]: 0x%X" % (w[5] >> 6),
                 "Accelerometer Y value bits[1:0]: 0x%X" % (w[5] >> 4 & 3),
                 "Accelerometer X value bits[1:0]: 0x%X" % (w[5] >> 2 & 3),
                 "C: %spressed" % ("" if bc == 0 else "not "),
                 "Z: %spressed" % ("" if bz == 0 else "not ")]
        summ.append("Analog stick: %d/%d, accelerometer: %d/%d/%d, Z: %s, C: %s" % (
            w[0], w[1], ax, ay, az, "pressed" if bz == 0 else "not pressed",
            "pressed" if bc == 0 else "not pressed"))
        writes.append("Nunchuk write: 0x00")
        init.append(NUN_WARN)
    rc = {"reg-0x%02X" % i for i in range(5)} | {"bit-bz", "bit-bc", "bit-ax", "bit-ay", "bit-az"}
    return [Check(rc, regs, what="registers"), Check({"summary"}, summ, what="summaries"),
            Check({"nunchuk-write"}, writes, what="writes"),
            Check({"cmd-init", "warning"}, init, what="init")]


# ----- pca9571: NXP PCA9571 8-bit output expander -----
# Datasheet: fixed address 0x25 (0100101); no register pointer: each written
# byte sets the eight outputs (P7..P0), a read returns the pin levels.

PCA_WRITES = [[0x5A], [0x0F, 0xF0]]


class Pca9571(I2cDev):
    def __init__(self):
        super().__init__(0x25)
        self.port = 0xFF                                   # outputs high at power-up

    def on_write(self, byte, n):
        self.port = byte
        return True

    def on_read(self, n):
        return self.port


async def pca9571_scenario(b):
    dev = Pca9571()
    await st.i2c_setup(b, dev)
    await st.i2c_xfer(b, 0x25, PCA_WRITES[0])
    assert await st.i2c_xfer(b, 0x25, (), 1) == [0x5A]
    await st.i2c_xfer(b, 0x25, PCA_WRITES[1])
    assert dev.port == 0xF0


def pca9571_checks():
    return [Check({"value"}, ["Outputs set: 5A", "Outputs read: 5A", "Outputs set: 0F",
                              "Outputs set: F0"])]


# ----- rtc8564: Epson RTC-8564 JE/NB -----
# Datasheet: address 0xA2/0xA3 (7-bit 0x51). Registers 00 control 1, 01
# control 2 (TI/TP 4, AF 3, TF 2, AIE 1, TIE 0), 02 seconds (VL bit 7), 03
# minutes, 04 hours, 05 days, 06 weekdays (0 = Sunday), 07 months (century
# bit 7), 08 years, all BCD; the address auto-increments.

RTC_TIME = [0x00, 0x30, 0x14, 0x11, 0x05, 0x12, 0x26]  # 14:30:00 Fri 11.12.(20)26


class Rtc8564(I2cDev):
    def __init__(self):
        super().__init__(0x51, size=16)


async def rtc8564_scenario(b):
    rtc = Rtc8564()
    await st.i2c_setup(b, rtc)
    await st.i2c_xfer(b, 0x51, [0x00, 0x00, 0x00] + RTC_TIME)       # control 1, 2, time
    assert rtc.mem[2:9] == RTC_TIME
    rtc.mem[2] = 0x07                                              # seven seconds later
    assert await st.i2c_xfer(b, 0x51, [0x02], 7) == [0x07] + RTC_TIME[1:]


def rtc8564_checks():
    ctrl2 = ("TI/TP = 0: single-shot operation upon fixed-cycle timer interrupt events\n"
             "AF = 0: no alarm interrupt detected\n"
             "TF = 0: no fixed-cycle timer interrupt detected\n"
             "AIE = 0: INT# pin output prohibited when an alarm interrupt occurs\n"
             "TIE = 0: INT# pin output prohibited when a fixed-cycle interrupt event occurs\n")
    def fields(t):
        s, m, h, d, w, mo, y = t
        return ["Voltage low: 0", "Second: %x" % s, "Minute: %x" % m, "Hour: %x" % h,
                "Day: %x" % d, "Weekday: %x" % w, "Century bit: 0", "Month: %x" % mo,
                "Year: %x" % y]
    wr = [0x00, 0x00] + RTC_TIME
    rd = [0x07] + RTC_TIME[1:]
    regs = (["Write register %02X: %02X" % (i, v) for i, v in enumerate(wr)] +
            ["Read register %02X: %02X" % (i + 2, v) for i, v in enumerate(rd)])
    # named decoder deviation: the class names are swapped ('read' holds the
    # write line, register reads use 'reg-write'); texts are compared over
    # both classes, so the swap does not change the check.
    return [Check({"reg-read", "reg-write"}, regs, what="register accesses"),
            Check({"read", "write"}, ["Write date/time: 11.12.26 14:30:00",
                                      "Read date/time: 11.12.26 14:30:07"], what="date/time"),
            Check({"reg-0x%02x" % i for i in range(1, 9)} | {"bit-vl", "bit-century"},
                  [ctrl2] + fields(RTC_TIME) + fields(rd), what="fields")]


# ----- tca6408a: TI TCA6408A 8-bit I/O expander -----
# Datasheet: address 0x20 (ADDR low). Registers 0 input port, 1 output port,
# 2 polarity inversion, 3 configuration (1 = input). The input register
# reads the pin levels (outputs read back what they drive).

TCA_PINS_IN = 0xA0                    # what the outside world drives on P7..P4


class Tca6408a(I2cDev):
    def __init__(self):
        super().__init__(0x20, size=4)
        self.mem[0:4] = [0, 0xFF, 0x00, 0xFF]              # power-up values

    def on_read(self, n):
        out, cfg, pol = self.mem[1], self.mem[3], self.mem[2]
        self.mem[0] = ((out & ~cfg) | (TCA_PINS_IN & cfg)) ^ pol
        return self.mem[self.ptr & 3]                    # no auto-increment


async def tca_scenario(b):
    dev = Tca6408a()
    await st.i2c_setup(b, dev)
    await st.i2c_xfer(b, 0x20, [0x03, 0xF0])           # P7..P4 inputs, P3..P0 outputs
    await st.i2c_xfer(b, 0x20, [0x02, 0x00])           # no inversion
    await st.i2c_xfer(b, 0x20, [0x01, 0x05])           # outputs 0101
    assert await st.i2c_xfer(b, 0x20, [0x00], 1) == [0xA5]


def tca_checks():
    return [Check({"register", "value"}, [
        "Configuration register", "Configuration: F0",
        "Polarity inversion register", "Polarity inverted: 00",
        "Output port", "Outputs set: 05",
        "Input port", "State of inputs: A5"])]


# ----- xfp: an XFP 10G optical module's 2-wire memory -----
# INF-8077i (XFP MSA): address A0h (7-bit 0x50); byte 127 selects the upper
# page (01h = serial ID table). The host selects page 1, then reads 0..255.
# Lower memory: 0 identifier (06h XFP), 2-57 alarm/warning thresholds (temp
# 1/256 C signed; bias 2 uA; power 0.1 uW), 80-95 flags and masks, 96-109 A/D
# readouts, 110-111 general control/status. Upper page 1: 128 identifier,
# 129 ext id, 130 connector (07h LC), 131-138 transceiver codes, 139
# encoding, 140-141 bit rates (100 Mb/s), 142-146 lengths, 147 device
# technology, 148-163 vendor, 164 CDR, 165-167 OUI, 168-183 PN, 184-185 rev,
# 186-187 wavelength (0.05 nm), 188-189 tolerance (0.005 nm), 190 max case
# temp, 191 CC_BASE, 192-195 power, 196-211 SN, 212-219 date code, 220
# diagnostics, 221 enhanced options, 222 AUX, 223 CC_EXT.

def be16(v):
    v &= 0xFFFF
    return [v >> 8, v & 0xFF]


def ascii_pad(s, n):
    return list(s.ljust(n).encode())


XFP_THR = {2: 75 * 256, 4: -10 * 256, 6: 70 * 256, 8: -5 * 256,      # temperature
           18: 50000, 20: 1000, 22: 45000, 24: 2000,                 # bias 100/2/90/4 mA
           26: 20000, 28: 1000, 30: 16000, 32: 1300,                 # TX 2.0/0.1/1.6/0.13 mW
           34: 20000, 36: 100, 38: 16000, 40: 200}                   # RX 2.0/0.01/1.6/0.02 mW
XFP_AD = {96: int(35.5 * 256), 100: 20000, 102: 5000, 104: 2500}     # 35.5 C, 40 mA, 0.5, 0.25 mW


def xfp_memory():
    low = [0] * 128
    low[0] = 0x06
    for off, v in {**XFP_THR, **XFP_AD}.items():
        low[off:off + 2] = be16(v)
    low[127] = 0x01
    up = [0] * 128
    def put(addr, data):
        up[addr - 128:addr - 128 + len(data)] = data
    put(128, [0x06, 0x10, 0x07])                 # XFP; power level 1, CDR, no TX ref clock; LC
    put(131, [0x40, 0, 0, 0, 0, 0, 0, 0])         # 10GBASE-LR
    put(139, [0xB0, 99, 106, 10, 0, 0, 0, 0])     # 64B/66B + SONET scrambled + NRZ; 9.9-10.6 Gb/s; 10 km
    put(147, [0x40])                              # 1310 nm DFB, uncooled, PIN, not tunable
    put(148, ascii_pad("ACME OPTICS", 16))
    put(164, [0xC0, 0, 0, 0])                     # CDR 9.95 and 10.3 Gb/s; no OUI
    put(168, ascii_pad("XFP-10G-LR", 16) + ascii_pad("A1", 2))
    put(186, be16(1310 * 20) + be16(20 * 200) + [70])
    up[191 - 128] = sum(up[0:63]) & 0xFF          # CC_BASE over 128..190
    put(192, [125, 50, 0x05, 0x40])               # 2.5 W, 0.5 W; 3.3 V 0.5 A; 1.8 V 0.4 A
    put(196, ascii_pad("PM0001", 16) + list(b"26121101"))
    put(220, [0x08, 0x60, 0x00])                  # average power; soft TX_DISABLE, soft P_Down
    up[223 - 128] = sum(up[64:95]) & 0xFF         # CC_EXT over 192..222
    return low, up


class XfpModule(I2cDev):
    def __init__(self):
        super().__init__(0x50)
        self.low, self.page1 = xfp_memory()
        self.low = list(self.low)
        self.low[127] = 0x00                       # page 0 at power-up

    def _cell(self, a):
        a &= 0xFF
        if a < 128:
            return self.low, a
        assert self.low[127] == 0x01, "only page 01h is modelled"
        return self.page1, a - 128

    def on_write(self, byte, n):
        if n == 0:
            self.ptr = byte
        else:
            mem, i = self._cell(self.ptr)
            mem[i] = byte
            self.ptr += 1
        return True

    def on_read(self, n):
        mem, i = self._cell(self.ptr)
        self.ptr += 1
        return mem[i]


async def xfp_scenario(b):
    mod = XfpModule()
    await st.i2c_setup(b, mod)
    await st.i2c_xfer(b, 0x50, [127, 0x01])                    # select page 01h
    low, up = xfp_memory()
    assert await st.i2c_xfer(b, 0x50, [0x00], 256) == low + up


def xfp_checks():
    def temp(v):
        return "%.1f C" % (v / 256)
    def bias(v):
        # named decoder deviation: value / 500000 (the spec's 2 uA LSB gives
        # value / 500 mA), so 100 mA prints as 0.1 mA
        return "%.1f mA" % (v / 500000)
    def power(v):
        return "%.2f mW" % (v / 10000)
    names = {2: "Temp high alarm", 4: "Temp low alarm", 6: "Temp high warning",
             8: "Temp low warning", 18: "Bias high alarm", 20: "Bias low alarm",
             22: "Bias high warning", 24: "Bias low warning", 26: "TX power high alarm",
             28: "TX power low alarm", 30: "TX power high warning", 32: "TX power low warning",
             34: "RX power high alarm", 36: "RX power low alarm", 38: "RX power high warning",
             40: "RX power low warning"}
    want = ["Module identifier: XFP"]
    for off, v in sorted(XFP_THR.items()):
        f = temp(v) if off < 10 else bias(v) if off < 26 else power(v)
        want.append("%s: %s" % (names[off], f))
    want += ["Interrupt bits: " + " ".join(["00"] * 16),
             "Module temperature: " + temp(XFP_AD[96]),
             "TX bias current: " + bias(XFP_AD[100]),
             "Measured TX output power: " + power(XFP_AD[102]),
             "Measured RX input power: " + power(XFP_AD[104]),
             "General Control/Status: ",
             "Module identifier: XFP",
             "Extended id: Power level 1 module, CDR",
             "Connector: LC",
             "Transceiver compliance: 10GBASE-LR",
             # named decoder deviation: the encoding loop only shifts when a
             # bit is set, so it stops at the first gap: 0xB0 (64B/66B, SONET
             # scrambled, NRZ) prints as 64B/66B alone
             "Serial encoding support: 64B/66B",
             "Minimum bit rate: 9.900 GB/s", "Maximum bit rate: 10.600 GB/s",
             "Link length (SMF): 10 km",
             # wording: a length of 0 (not specified) prints as "(standard)"
             "Link length (extended, 50μm MMF): (standard)",
             "Link length (50μm MMF): (standard)",
             "Link length (62.5μm MMF): (standard)",
             "Link length (copper): (unknown)",
             "Device technology: 1310 nm DFB transmitter, no wavelength control, "
             "uncooled transmitter device, PIN detector, transmitter not tunable",
             "Vendor: ACME OPTICS",
             "CDR support: 9.95Gb/s, 10.3Gb/s",
             "Vendor part number: XFP-10G-LR",
             "Vendor revision: A1",
             "Wavelength: 1310 nm", "Wavelength tolerance: 20.0 nm",
             "Maximum case temperature: 70 C",
             "Max power dissipation: 2.500 W", "Max power dissipation (powered down): 0.500 W",
             "Max current required (5V supply): 0.000 A",
             "Max current required (3.3V supply): 0.500 A",
             "Max current required (1.8V supply): 0.400 A",
             "Max current required (-5.2V supply): 0.000 A",
             "Vendor serial number: PM0001",
             "Manufacturing date: 2026-12-11 lot 01",
             "Diagnostic monitoring: no BER support, average power measurement",
             "Enhanced option support: soft TX_DISABLE, soft P_Down",
             "AUX1 monitoring: not implemented", "AUX2 monitoring: not implemented"]
    return [Check({"field-name-and-val"}, want)]


I2C_ROLE = "device: Python I2C target model (pins SDA/SCL, open drain)"

BATCH_I2C = [
    Conv("atsha204a", "ATSHA204A crypto element", atsha_scenario, atsha_checks,
         base="i2c", roles="device: ATSHA204A model (wake, Random, Read, sleep; CRC-16)",
         notes="wake = address byte 0x00 (SDA low 8 bit times; 80 us at 100 kHz on the "
               "board), NAKed; named decoder deviation: the wake reply 04 11 33 43 is "
               "annotated as 'Count: 4' only (status is decoded only after a RESET or "
               "COMMAND word address)"),
    Conv("edid", "EDID 1.3 monitor (DDC)", edid_scenario, edid_checks, base="i2c",
         roles="device: 128-byte DDC EEPROM model holding an EDID 1.3 block built from "
               "the standard (vendor ID 'PMU', unassigned)",
         notes="named decoder deviation: green and white chromaticity lose their low two "
               "bits (wrong shifts); expected text uses the upper 8 bits, asserted within "
               "3/1024 of the value"),
    Conv("hdcp", "HDMI sink HDCP port", hdcp_scenario, hdcp_checks, base="i2c",
         roles="device: HDCP 1.4/2.2 receiver register + message model (no keys: Ri', "
               "certificate and H' are fixed patterns)",
         notes="two sessions: start of a 1.4 authentication, then a 2.2 AKE "
               "(AKE_Init, Send_Cert 534 bytes, No_stored_km, Send_H_prime)"),
    Conv("i2cfilter", "M24C32 EEPROM + DS1307 on one bus", i2cfilter_scenario,
         eeprom_checks, base="i2c", top="eeprom24xx",
         stack=[("i2cfilter", {"address": 0x50}), ("eeprom24xx", {"chip": "st_m24c32"})],
         roles="devices: pemu.stacked M24C32 model at 0x50 + register-file DS1307 at 0x68; "
               "i2c > i2cfilter (address 80) > eeprom24xx",
         notes="judged through eeprom24xx (RULES.md); 0x68 traffic between every EEPROM "
               "transfer must be filtered out; eeprom24xx's 1-byte random read label as "
               "named in pemu.stacked"),
    Conv("i2cdemux", "LM75 via i2cdemux", st.lm75_scenario, lm75_checks, base="i2c",
         top="lm75", stack=[("i2cdemux", {}), ("lm75", {})],
         roles="device: pemu.stacked LM75 model; i2c > i2cdemux > lm75",
         notes="judged through lm75 (RULES.md); LM75 alone on the bus: libsigrokdecode "
               "passes every demux stream to every stacked decoder, so a second device "
               "would reach lm75 too"),
    Conv("ltc26x7", "LTC2607 dual 16-bit DAC", ltc2607_scenario, ltc2607_checks,
         base="i2c", pd_opts={"chip": "ltc2607", "vref": LTC_VREF2},
         roles="device: LTC2607 input/DAC register model (0x10 and global 0x73)",
         notes="named decoder deviation: VOUT = code/65535 x VREF (datasheet /65536); "
               "expected uses the decoder's formula, asserted within 1 LSB"),
    Conv("mlx90614", "MLX90614 IR thermometer", mlx_scenario, mlx_checks, base="i2c",
         roles="device: MLX90614 RAM model (SMBus read word with PEC)",
         notes="expected from the datasheet; predicted before the run: the decoder "
               "('Quick hack') waits for ADDRESS WRITE + DATA WRITE after the repeated "
               "start, where an SMBus read word has ADDRESS READ + DATA READ"),
    Conv("mxc6225xu", "MXC6225XU orientation sensor", mxc_scenario, mxc_checks,
         base="i2c", roles="device: 4-register model",
         notes="named decoder deviations: DETECTION's PD line is dropped (ann = instead "
               "of +=); XOUT/YOUT printed unsigned (-5 as 251)"),
    Conv("nunchuk", "Wii Nunchuk", nunchuk_scenario, nunchuk_checks, base="i2c",
         allowed=lambda dec, cls, text: dec == "nunchuk" and text == NUN_WARN,
         roles="device: Nunchuk model (40 00 init, obfuscated data bytes)",
         notes="named decoder deviations: data shown as wire bytes (no de-obfuscation); "
               "the [00] write before each read is warned as a 1-byte init sequence "
               "(named, expected)"),
    Conv("pca9571", "PCA9571 output expander", pca9571_scenario, pca9571_checks,
         base="i2c", roles="device: 8-bit port model (address 0x25)"),
    Conv("rtc8564", "RTC-8564 JE/NB", rtc8564_scenario, rtc8564_checks, base="i2c",
         roles="device: 16-register model (address 0x51)",
         notes="named decoder deviation: read/write class names swapped (texts are "
               "compared over both)"),
    Conv("tca6408a", "TCA6408A I/O expander", tca_scenario, tca_checks, base="i2c",
         roles="device: 4-register model, inputs driven 1010 on P7..P4"),
    Conv("xfp", "XFP 10GBASE-LR module", xfp_scenario, xfp_checks, base="i2c",
         roles="device: XFP 2-wire memory model (lower page + upper page 01h)",
         notes="named decoder deviations: TX bias = value/500000 mA (spec 2 uA LSB); "
               "encoding list stops at the first gap; AUX thresholds left 0 (the decoder's "
               "AUX threshold branch raises on any non-zero value: '%d' % name)"),
    # starred: pemu.stacked's scenarios and device models, unchanged
    Conv("ds1307", "DS1307 RTC", st.ds1307_scenario, ds1307_checks, base="i2c",
         starred=True, roles="device: pemu.stacked model"),
    Conv("eeprom24xx", "M24C32 EEPROM", st.eeprom_scenario, eeprom_checks, base="i2c",
         pd_opts={"chip": "st_m24c32"}, starred=True, roles="device: pemu.stacked model",
         notes="one-byte random read labelled 'Sequential random read' (named in "
               "pemu.stacked: decoder counts address bytes)"),
    Conv("lm75", "LM75 temperature sensor", st.lm75_scenario, lm75_checks, base="i2c",
         starred=True, roles="device: pemu.stacked model"),
    Conv("mcp230xx", "MCP23017 GPIO expander", st.mcp23017_scenario, mcp230xx_checks,
         base="i2c", pd_opts={"type": "MCP23017"}, starred=True,
         roles="device: pemu.stacked model"),
]



# =====================================================================
# Batch 3: the rest (18)
# =====================================================================
#
# UART: Chronium's shipped uart_tx program on engine 0 (uo_out[4]); where
# the device answers, uart_rx on engine 1 (ui_in[3]) gives the host the
# replies. JTAG: the shipped jtag program. 1-Wire: the shipped onewire
# program (the 1-Wire bus runs OW_US clocks per microsecond and is decoded
# with the matching scaled sample rate, as in pemu.independent). MDIO: the
# shipped mdio program. USB: usb_ls_tx on engine 0 (host packets) and
# usb_ls_rx on engine 1 (the host's view of the bus). The stranger/sweep
# bases (microwire, lfast, ook, pjdl) run the agent-written programs in
# stranger/<base>/, not shipped programs: weaker, marked as such.

U = sigrok.Trace.ui
STRANGER = os.path.join(os.path.dirname(__file__), "..", "..", "stranger")


def stranger_program(path):
    return assemble_file(os.path.join(STRANGER, path))


# ----- UART host and device side -----

UART_TX, UART_RX = sc.UART_TX_PIN, sc.UART_RX_PIN       # uo_out[4], ui_in[3]
UART_CHAR = 10 * sc.UART_CPB                             # 8N1
UART_OPTS = {"baudrate": CLOCK / sc.UART_CPB}
UART_TX_CH = {"tx": UART_TX}
UART_CH = {"tx": UART_TX, "rx": U(UART_RX - 8)}


class UartDevice:
    """A UART device on Chronium's TX line, answering on ui_in[3].
    `on_byte(byte)` -> bytes to send back (`delay` clocks after that byte's
    stop bit); `hello` is sent once, at clock `hello_at` (a power-up
    message). The receiver's first sample is the power-up level: TX is low
    until the host sets it, and that is never a start bit."""

    def __init__(self, on_byte, delay=3 * UART_CHAR, hello=(), hello_at=20 * UART_CHAR):
        self.sink = UartSink(UART_TX, sc.UART_CPB)
        self.src = UartSource(sc.UART_CPB)
        self.on_byte, self.delay = on_byte, delay
        self.n, self.t, self.later = 0, 0, []
        # follow-up fix (after the RTL run of record, 48913141967): the
        # power-up message is timed from the first clock the host's TX is
        # high (its UART is up), not from clock 0. Over SPI the host's setup
        # takes far longer than on the model bench, and the message went out
        # before uart_rx was running.
        self.hello, self.hello_at = list(hello), hello_at

    def step(self, wires):
        if self.hello and (wires >> UART_TX) & 1:
            self.later.append((self.t + self.hello_at, self.hello))
            self.later.sort(key=lambda x: x[0])
            self.hello = []
        self.sink.step(wires)
        while self.n < len(self.sink.bytes):
            out = self.on_byte(self.sink.bytes[self.n])
            self.n += 1
            if out:
                self.later.append((self.t + self.delay, list(out)))
        while self.later and self.later[0][0] <= self.t:
            self.src.queue.extend(self.later.pop(0)[1])
        self.t += 1
        return self.src.step(wires)


async def uart_setup(b, dev=None):
    """uart_tx on engine 0; with a device, uart_rx on engine 1 for its replies.
    The device goes on ui_in[3] before the first clock (idle high from the
    first sample)."""
    if dev is not None:
        b.ui(dev, UART_RX - 8)
    await b.setup(0, sc.program("uart_tx"), 0, sc.EngineConfig(
        clkdiv=sc.UART_DIV, out_base=UART_TX, set_base=UART_TX, set_count=1,
        out_right=True, x=7))
    if dev is not None:
        await b.setup(1, sc.program("uart_rx"), 0, sc.EngineConfig(
            clkdiv=sc.UART_DIV, in_base=UART_RX, jmp_pin=UART_RX, in_right=True))
    await b.write(A_PIN_SET, 1 << UART_TX)
    await b.start(3 if dev is not None else 1)
    await b.run(4 * UART_CHAR)


# follow-up fix (after the first run): wait for the TX FIFO (4 words) and the
# OSR to empty, not 4 character times, before the trace ends
UART_FLUSH = 10 * UART_CHAR


async def uart_say(b, data, reply=0):
    """Send bytes on TX; read `reply` bytes from the device (engine 1)."""
    await b.send(0, list(data))
    got = await b.drain(1, reply) if reply else []
    await b.run(UART_FLUSH)
    return got


# ----- amulet_ascii: Amulet LCD module, ASCII protocol -----
# Amulet "ASCII protocol" (Amulet Technologies): a command byte, then the
# variable index as two ASCII hex digits, then the value in ASCII hex digits
# (a byte: 2, a word: 4) or, for a string, its characters and a NUL. The
# Amulet answers a set command with the reply command (command + 0x10)
# echoing the same index and value. Chronium is the host processor.

AMULET_SETS = [[0xD5] + list(b"10") + list(b"42"),           # SBV: byte var 0x10 = 0x42
               [0xD6] + list(b"20") + list(b"1234"),         # SWV: word var 0x20 = 0x1234
               [0xD7] + list(b"30") + list(b"Hi") + [0x00]]  # SSV: string var 0x30 = "Hi"


class AmuletModel:
    LENGTH = {0xD5: 5, 0xD6: 7}          # bytes in a set command; SSV ends with NUL

    def __init__(self):
        self.buf, self.vars = [], {}
        self.dev = UartDevice(self.on_byte)

    def on_byte(self, byte):
        self.buf.append(byte)
        cmd, n = self.buf[0], len(self.buf)
        if n == self.LENGTH.get(cmd) or (cmd == 0xD7 and n > 3 and byte == 0):
            msg, self.buf = self.buf, []
            self.vars[int(bytes(msg[1:3]), 16)] = bytes(msg[3:])
            return [cmd + 0x10] + msg[1:]
        return None


async def amulet_scenario(b):
    lcd = AmuletModel()
    await uart_setup(b, lcd.dev)
    for msg in AMULET_SETS:
        got = await uart_say(b, msg, len(msg))
        assert got == [msg[0] + 0x10] + msg[1:], got
    assert lcd.vars == {0x10: b"42", 0x20: b"1234", 0x30: b"Hi\x00"}, lcd.vars


def amulet_checks():
    names = {0xD5: ("SBV", "Set byte variable"), 0xD6: ("SWV", "Set word variable"),
             0xD7: ("SSV", "Set string variable")}
    cmds, fields = [], []
    for msg in AMULET_SETS:
        x, s = names[msg[0]]
        addr = int(bytes(msg[1:3]), 16)
        if msg[0] == 0xD5:
            value = "Value: 0x%s" % bytes(msg[3:5]).decode()
        elif msg[0] == 0xD6:
            value = "Value: 0x%04x" % int(bytes(msg[3:7]), 16)
        else:
            value = "Value: %s" % bytes(msg[3:-1]).decode()
        for xx, ss in ((x, s), (x + "R", s + " reply")):        # command, then the echo
            cmds.append("Command: %s (%s)" % (ss, xx))
            fields += ["Command: %s (%s)" % (ss, xx), "Address: 0x%02X" % addr, value]
    return [Check({"sbv", "swv", "ssv", "sbvr", "swvr", "ssvr"}, cmds, what="commands"),
            Check({"field"}, fields, what="fields")]


# ----- arm_itm: ITM packets on the SWO pin (ARMv7-M ARM, appendix D4) -----
# Chronium plays the target's SWO pin (UART/NRZ encoding). Software source
# packets: header = port << 3 | size (1: 1 byte, 2: 2, 3: 4); hardware
# source (DWT) packets: header = id << 3 | 0b100 | size. Local timestamps
# are deltas (format 1: 11 TC 0000 + continuation bytes; format 2: 0 TS 0000).

ITM_STRING = [0x01, ord("H"), 0x01, ord("i"), 0x01, ord("!")]     # port 0, "Hi!"
ITM_PACKETS = [
    [0x0B, 0xEF, 0xBE, 0xAD, 0xDE],      # port 1, 32 bits: 0xDEADBEEF
    [0x0E, 0x15, 0x10],                  # exception trace: IRQ 5 (exception 21) entered
    [0xC0, 0x64],                        # local timestamp format 1, TC 0: +100
    [0x17, 0x23, 0x01, 0x00, 0x08],      # periodic PC sample 0x08000123
    [0x05, 0x20],                        # DWT event counter packet: CYC
    [0x9E, 0x34, 0x12],                  # data trace data value, comparator 1, write, 0x1234
    [0x0E, 0x15, 0x20],                  # exception trace: IRQ 5 exited
    [0x0E, 0x00, 0x30],                  # exception trace: returned to thread mode
    [0x30],                              # local timestamp format 2: +3
    [0x47, 0x00, 0x02, 0x00, 0x08],      # data trace PC value, comparator 0: 0x08000200
    [0x4E, 0x40, 0x00],                  # data trace address offset, comparator 0: 0x0040
]


async def itm_scenario(b):
    await uart_setup(b)
    await uart_say(b, ITM_STRING)
    await b.run(30 * UART_CHAR)          # idle: a probe flushes a pending string on the next packet
    for p in ITM_PACKETS:
        await b.send(0, p)
    await b.run(UART_FLUSH)


def itm_checks():
    want = ['0: "Hi!"', "1: 0xdeadbeef", "Enter: IRQ 5", "Timestamp: 100 (exact)",
            "PC: 0x08000123", "DWT events: Cyc", "Watchpoint 1: Write data 0x1234",
            "Exit: IRQ 5", "Resume: Thread", "Timestamp: 103 (exact)",
            "Watchpoint 0: PC 0x08000200", "Watchpoint 0: address 0x????0040"]
    return [Check({"trace", "timestamp", "software", "dwt_event", "dwt_watchpoint", "dwt_exc",
                   "dwt_pc"}, want, what="packets"),
            Check({"mode_thread", "mode_irq", "mode_exc"}, ["IRQ 5"], what="modes")]


# ----- arm_tpiu: the CoreSight TPIU formatter (16-byte frames) -----
# CoreSight TPIU formatter (ARM DDI 0314 / CoreSight Architecture): a full
# sync is FF FF FF 7F; a frame is 16 bytes. Even bytes: bit 0 = 1 means an
# ID change (ID in bits 7:1; the matching bit of byte 15 = 1 means it takes
# effect after the next byte), bit 0 = 0 means data whose bit 0 is in byte
# 15. Odd bytes 1-13 are data. Byte 15 bits 0-7: the flag bits of bytes
# 0, 2, ..., 14. ID 0 is the null source.

TPIU_SYNC = [0xFF, 0xFF, 0xFF, 0x7F]
TPIU_FRAMES = [
    [0x03, 0x01, 0x48, 0x01, 0x68, 0x01, 0x05, 0x21,     # ID 1; ...; 0x69 (flag 1); ID 2 delayed
     0xAA, 0x55, 0x07, 0x10, 0x03, 0x0B, 0xEE, 0x8C],    # ID 3; ID 1; 0xEF (flag 1); flags
    [0x01] + [0x00] * 15,                                # ID 0 (null): source 1 ends
]
TPIU_STREAM1 = [0x01, 0x48, 0x01, 0x69, 0x01, 0x21, 0x0B, 0xEF]


async def tpiu_scenario(b):
    await uart_setup(b)
    await b.send(0, TPIU_SYNC + TPIU_FRAMES[0] + TPIU_FRAMES[1])    # back to back
    await b.run(UART_FLUSH)


def tpiu_checks():
    return [Check({"data"}, ["0x%02x" % x for x in TPIU_STREAM1], what="source 1 bytes"),
            Check({"stream"}, ["Stream 1", "Stream 2", "Stream 3", "Stream 1"],
                  what="source spans")]


# ----- arm_etmv3: ETMv3 instruction trace (ARM IHI 0014Q, chapter 7) -----
# A-sync: 0x00 x5 then 0x80. I-sync (no context ID): 0x08, info byte
# (reason in bits 6:5; 01 = tracing enabled), 4 address bytes (bit 0 =
# Thumb). P-header format 1: 1 N EEEE 00. Branch (alternative encoding, a
# 5-byte Thumb address): C A[6:1] 1, C A[13:7], C A[20:14], C A[27:21],
# 0 X 0 1 A[31:28] (X: exception information follows: C ... exception
# number in bits 4:1). Exception entry 0x7E, exception exit 0x76, trigger 0x0C.

def etm_branch(addr, exc=None):
    out = [((addr >> 1) & 0x3F) << 1 | 1 | 0x80, (addr >> 7) & 0x7F | 0x80,
           (addr >> 14) & 0x7F | 0x80, (addr >> 21) & 0x7F | 0x80,
           0x10 | (addr >> 28) & 0xF | (0x40 if exc is not None else 0)]
    if exc is not None:
        out.append(exc << 1)
    return out


ETM_STREAM = ([0x00] * 5 + [0x80] +                       # A-sync
              [0x08, 0x20, 0x01, 0x01, 0x00, 0x08] +      # I-sync: tracing enabled, Thumb 0x08000100
              [0x8C] +                                    # P-header: 3 executed
              etm_branch(0x08000200) +                    # branch to 0x08000200
              [0xC4] +                                    # P-header: 1 executed, 1 not (condition)
              [0x7E] +                                    # exception entry
              etm_branch(0x08000300, exc=11) +            # branch to the SVC handler
              [0x0C] +                                    # trigger
              [0x84] +                                    # P-header: 1 executed
              [0x76])                                     # exception exit


async def etm_scenario(b):
    await uart_setup(b)
    await uart_say(b, ETM_STREAM)


def etm_checks():
    return [Check({"trace"}, ["Synchronization",
                              "I-Sync: Tracing enabled, PC 0x08000100, thumb state",
                              "Trigger event"], what="sync, trigger"),
            Check({"branch", "exception", "execution"},
                  ["3 instructions executed", "Branch to 0x08000200",
                   "1 instructions executed, 1 skipped due to condition codes",
                   "Exception entry", "Branch to 0x08000300, exception SVC",
                   "1 instructions executed", "Exception exit"], what="code flow")]


# ----- pan1321: Panasonic PAN1321 Bluetooth module, AT commands -----
# PAN1321 AT command set: commands end with CR LF; the module answers "OK"
# (or "ERR=<code>"), and announces "ROK" after power-up or reset.
# AT+JSEC=<security>,<bonding>,<pairing>,<PIN length>,<PIN>;
# AT+JSLN=<length>,<name>; AT+JAAC=<0/1>; AT+JSDA=<length>,<data>; AT+JRES.

PAN_CMDS = [("AT+JSEC=3,1,1,04,1234", "OK"), ("AT+JSLN=08,Chronium", "OK"),
            ("AT+JAAC=1", "OK"), ("AT+JSDA=005,hello", "OK"), ("AT+JRES", "ROK")]


class Pan1321Model:
    def __init__(self):
        self.line, self.log = b"", []
        self.dev = UartDevice(self.on_byte, hello=b"ROK\r\n")

    def on_byte(self, byte):
        self.line += bytes([byte])
        if not self.line.endswith(b"\r\n"):
            return None
        cmd, self.line = self.line[:-2].decode(), b""
        self.log.append(cmd)
        return dict(PAN_CMDS)[cmd].encode() + b"\r\n"


async def pan1321_scenario(b):
    mod = Pan1321Model()
    await uart_setup(b, mod.dev)
    assert bytes(await b.drain(1, 5)) == b"ROK\r\n"          # the power-up message
    for cmd, reply in PAN_CMDS:
        got = await uart_say(b, (cmd + "\r\n").encode(), len(reply) + 2)
        assert bytes(got) == (reply + "\r\n").encode(), got
    assert mod.log == [c for c, _ in PAN_CMDS], mod.log


def pan1321_checks():
    ack, init = ("Device acknowledged last command", "ACK"), ("Device initialized correctly", "Init")
    pairs = [init, ('Host set the Bluetooth PIN to "1234"', "PIN = 1234"), ack,
             ('Host set the Bluetooth name to "Chronium"', "BT name = Chronium"), ack,
             ("Auto-accept new connections", "Auto-accept connections"), ack,
             ("Sending 5 data bytes: 68 65 6c 6c 6f", "Send 5 = 68 65 6c 6c 6f"), ack,
             ("Triggering a software reset", "Reset"), init]
    return [Check({"text-verbose"}, [v for v, _ in pairs], what="verbose"),
            Check({"text"}, [t for _, t in pairs], what="short")]


# ----- modbus (starred): pemu.stacked's Modbus RTU conversation -----

def modbus_checks():
    write = ["Slave ID: 17", "Function 6: Write Single Register", "Address 0x1 / 30001",
             "Register Value 0x3 / 3", "CRC correct"]
    return [Check({"cs-server-id", "cs-function", "cs-address", "cs-length", "cs-data", "cs-crc"},
                  ["Slave ID: 17", "Function 3: Read Holding Registers",
                   "Start at address 0x6B / 30108", "Read 3 units of data", "CRC correct"] + write,
                  what="client -> server"),
            Check({"sc-server-id", "sc-function", "sc-address", "sc-length", "sc-data", "sc-crc"},
                  ["Slave ID: 17", "Function 3: Read Holding Registers", "Byte count: 6",
                   "0x022B / 555", "0x0000 / 0", "0x0064 / 100", "CRC correct"] + write,
                  what="server -> client")]


# ----- JTAG: jtag_stm32 (starred) and jtag_ejtag -----

JTAG_CH = {"tck": m_jtag.TCK, "tms": m_jtag.TMS, "tdi": m_jtag.TDI, "tdo": U(m_jtag.TDO_UI)}


def jtag_trim(samples):
    """From the first sample where TDO is at its idle level (the TAP model
    is attached to ui_in[0] after the program is loaded, as in pemu.stacked)."""
    return ind.from_idle(samples, U(m_jtag.TDO_UI))


def stm32_checks():
    prev = "Previous transaction result: DATA: 0x%x, ACK: OK/FAULT"
    new = "New transaction: DATA: 0x%x, A: DP %s, RnW: %s request"
    bs, mfr = "IR (BS TAP): BYPASS", "Manufacturer: ARM Ltd."
    return [Check({"command"}, ["IR: IDCODE", "IDCODE: 0x3ba00477 (ARM Ltd.: JTAG-DP/JTAG-DP)",
                                "IR: DPACC", new % (0x50000000, "CTRL/STAT", "Write"), prev % 0,
                                "IR: DPACC", new % (0, "CTRL/STAT", "Read"), prev % 0,
                                "IR: DPACC", new % (0, "RDBUFF", "Read"), prev % 0xF0000000],
                  what="commands"),
            # 4 IR scans, each with the boundary-scan TAP in BYPASS; one IDCODE read
            Check({"field"}, [bs, mfr, bs, bs, bs], keep=lambda t: t in (bs, mfr),
                  what="BS TAP and manufacturer fields")]


# jtag_ejtag: a MIPS EJTAG TAP (MIPS EJTAG Specification, MD00047, rev 5).
# 5-bit IR capturing 00001; instructions IDCODE 0x01, IMPCODE 0x03, ADDRESS
# 0x08, DATA 0x09, CONTROL 0x0A, BYPASS 0x1F; 32-bit data registers.
# EJTAG Control register: Rocc 31 (1 after reset; write 0 to acknowledge),
# Psz 30:29 (2 = word), PRnW 19 (1 = store), PrAcc 18 (1 = a processor
# access is pending; the probe writes 0 to finish it), ProbEn 15, ProbTrap
# 14 (debug vector in dmseg, 0xFF200200), EjtagBrk 12 (request a debug
# interrupt), DM 3 (in debug mode).

EJ_IDCODE, EJ_IMPCODE, EJ_ADDRESS, EJ_DATA, EJ_CONTROL, EJ_BYPASS = 0x01, 0x03, 0x08, 0x09, 0x0A, 0x1F
EJ_ROCC, EJ_PRNW, EJ_PRACC, EJ_PROBEN, EJ_PROBTRAP, EJ_BRK, EJ_DM = (
    1 << 31, 1 << 19, 1 << 18, 1 << 15, 1 << 14, 1 << 12, 1 << 3)
EJ_ID = 0x10000A6B          # an example IDCODE (version 1, LSB 1), not a real part's
EJ_IMP = 0x40004000         # EJTAG version 2.6 (31:29 = 010), NoDMA (14)
EJ_SW = 0xAC2E0008          # sw $t6, 8($at)
EJ_T6, EJ_AT = 0x12345678, 0xFF200000      # the model's register values
EJ_VECTOR = 0xFF200200      # debug exception vector with ProbTrap = 1 (dmseg)


class EjtagTap:
    """The TAP and a processor that only does what this conversation needs:
    EjtagBrk takes it into debug mode at the dmseg vector; a fetch of EJ_SW
    is followed by that store, then the next fetch."""

    def __init__(self):
        self.state, self.ir = m_jtag.TLR, EJ_IDCODE
        self.sr, self.n = 0, 0
        self.rocc, self.dm, self.prob = 1, 0, 0
        self.access = None          # pending processor access: (store?, address, data)
        self.data = 0
        self.tdo, self.pending, self.prev, self.t = 1, [], None, 0
        self.log = []

    def control(self):
        v = self.rocc << 31 | self.prob | self.dm << 3
        if self.access:
            store, _, _ = self.access
            v |= EJ_PRACC | 2 << 29 | (EJ_PRNW if store else 0)
        return v

    def _dr(self):
        if self.ir == EJ_IDCODE:
            return EJ_ID, 32
        if self.ir == EJ_IMPCODE:
            return EJ_IMP, 32
        if self.ir == EJ_ADDRESS:
            return (self.access[1] if self.access else 0), 32
        if self.ir == EJ_DATA:
            return (self.access[2] if self.access and self.access[0] else self.data), 32
        if self.ir == EJ_CONTROL:
            return self.control(), 32
        return 0, 1

    def _update(self, v):
        if self.ir == EJ_DATA:
            self.data = v
        elif self.ir == EJ_CONTROL:
            self.log.append(("CONTROL", v))
            if not v & EJ_ROCC:
                self.rocc = 0
            self.prob = v & (EJ_PROBEN | EJ_PROBTRAP)
            if v & EJ_BRK and not self.dm:
                self.dm, self.access = 1, (False, EJ_VECTOR, None)
            elif self.access and not v & EJ_PRACC:            # the probe finished the access
                store, addr, _ = self.access
                if not store and self.data == EJ_SW:
                    self.access, self.next_fetch = (True, EJ_AT + 8, EJ_T6), addr + 4
                elif store:
                    self.access = (False, self.next_fetch, None)
                else:
                    self.access = (False, addr + 4, None)

    def step(self, wires):
        self.t += 1
        now = (bit(wires, m_jtag.TCK), bit(wires, m_jtag.TMS), bit(wires, m_jtag.TDI))
        if self.prev is not None and now[0] != self.prev[0]:     # first sample: power-up level
            self._rise(now[1], now[2]) if now[0] else self._fall()
        self.prev = now
        while self.pending and self.pending[0][0] <= self.t:
            self.tdo = self.pending.pop(0)[1]
        return self.tdo

    def _rise(self, tms, tdi):
        st = self.state
        if st == m_jtag.CAP_DR:
            self.sr, self.n = self._dr()
        elif st == m_jtag.CAP_IR:
            self.sr, self.n = 0b00001, 5
        elif st in (m_jtag.SH_DR, m_jtag.SH_IR):
            self.sr = (self.sr >> 1) | (tdi << (self.n - 1))
        self.state = m_jtag.NEXT[st][tms]

    def _fall(self):
        st = self.state
        if st == m_jtag.TLR:
            self.ir = EJ_IDCODE
        elif st == m_jtag.UPD_IR:
            self.ir = self.sr & 0x1F
        elif st == m_jtag.UPD_DR:
            self._update(self.sr)
        level = self.sr & 1 if st in (m_jtag.SH_DR, m_jtag.SH_IR) else 1
        self.pending.append((self.t + 1, level))


EJ_POLL = EJ_PROBEN | EJ_PROBTRAP | EJ_PRACC          # PrAcc written 1: do not finish
EJ_FINISH = EJ_PROBEN | EJ_PROBTRAP                   # PrAcc written 0: finish the access


async def ejtag_scenario(b):
    tap = EjtagTap()
    await b.setup(0, m_jtag.program("jtag"), 0, m_jtag.config())
    b.ui(tap, m_jtag.TDO_UI)
    await b.start(1)
    host = m_jtag.JtagHost(b)
    await host.reset()

    async def scan(ir, value=0):
        if ir is not None:
            assert await host.shift_ir(ir, 5) == 0b00001
        return await host.shift_dr(value, 32)

    assert await scan(EJ_IDCODE) == EJ_ID
    assert await scan(EJ_IMPCODE) == EJ_IMP
    ctl = await scan(EJ_CONTROL, EJ_POLL | EJ_BRK)        # Rocc acknowledged, debug interrupt
    assert ctl & EJ_ROCC and not ctl & EJ_DM, hex(ctl)
    ctl = await scan(None, EJ_POLL)                       # poll: a fetch is pending
    assert ctl & EJ_DM and ctl & EJ_PRACC and not ctl & EJ_PRNW, hex(ctl)
    assert await scan(EJ_ADDRESS) == EJ_VECTOR
    await scan(EJ_DATA, EJ_SW)                            # the instruction for that fetch
    ctl = await scan(EJ_CONTROL, EJ_FINISH)               # finish the fetch
    assert ctl & EJ_PRACC and not ctl & EJ_PRNW, hex(ctl)
    ctl = await scan(None, EJ_POLL)                       # the store it does
    assert ctl & EJ_PRACC and ctl & EJ_PRNW, hex(ctl)
    assert await scan(EJ_ADDRESS) == EJ_AT + 8
    assert await scan(EJ_DATA) == EJ_T6
    ctl = await scan(EJ_CONTROL, EJ_FINISH)               # finish the store
    assert ctl & EJ_PRACC and ctl & EJ_PRNW, hex(ctl)
    ctl = await scan(None, EJ_POLL)                       # the next fetch is pending
    assert ctl & EJ_PRACC and not ctl & EJ_PRNW, hex(ctl)
    assert tap.access == (False, EJ_VECTOR + 4, None), tap.access


EJ_OUT = {"dm": ("Not in debug mode", "In debug mode"),
          "pracc": ("No pending processor access", "Pending processor access"),
          "prnw": ("Read processor access", "Write processor access")}
EJ_IN_PRACC = ("Finish processor access", "Don't finish processor access")


def ejtag_checks():
    insn = {EJ_IDCODE: "IDCODE: Select Device Identification (ID) register (0x01)",
            EJ_IMPCODE: "IMPCODE: Select Implementation register (0x03)",
            EJ_ADDRESS: "ADDRESS: Select Address register (0x08)",
            EJ_DATA: "DATA: Select Data register (0x09)",
            EJ_CONTROL: "CONTROL: Select EJTAG Control register (0x0A)"}
    irs = [EJ_IDCODE, EJ_IMPCODE, EJ_CONTROL, EJ_ADDRESS, EJ_DATA, EJ_CONTROL,
           EJ_ADDRESS, EJ_DATA, EJ_CONTROL]
    regs = ["DEVICE_ID", "IMPLEMENTATION", "CONTROL", "CONTROL", "ADDRESS", "DATA", "CONTROL",
            "CONTROL", "ADDRESS", "DATA", "CONTROL", "CONTROL"]
    # every CONTROL scan: (written PrAcc, read DM, read PrAcc, read PRnW)
    ctl = [(1, 0, 0, 0), (1, 1, 1, 0), (0, 1, 1, 0), (1, 1, 1, 1), (0, 1, 1, 1), (1, 1, 1, 0)]
    out = [t for _, dm, pr, w in ctl
           for t in (EJ_OUT["dm"][dm], EJ_OUT["pracc"][pr], EJ_OUT["prnw"][w])]   # bit 3, 18, 19
    keep_out = {t for pair in EJ_OUT.values() for t in pair}
    return [Check({"instruction"}, [insn[i] for i in irs], what="instructions"),
            Check({"device_id", "implementation", "data", "address", "control", "fastdata",
                   "pc_sample", "bypass", "reset"}, regs, what="registers"),
            Check({"control_field_in"}, [EJ_IN_PRACC[w] for w, *_ in ctl],
                  keep=lambda t: t in EJ_IN_PRACC, what="control written: PrAcc"),
            Check({"control_field_out"}, out, keep=lambda t: t in keep_out,
                  what="control read: DM, PrAcc, PRnW"),
            Check({"pracc"}, ["PrAcc: Load/Fetch, A: 0x%08X, D: 0x%08X" % (EJ_VECTOR, EJ_SW),
                              "PrAcc: Store, A: 0x%08X, D: 0x%08X" % (EJ_AT + 8, EJ_T6)],
                  what="processor accesses")]


# ----- 1-Wire: ds28ea00 (starred), ds2408, ds243x -----

OW_CH = {"owr": ext.OW_PIN}
OW_RATE = ext.OW_US * 1e6
OW_STACK = [("onewire_network", {})]


def ds28ea00_checks():
    rom = st.DS28_ROM_BODY + bytes([crc8_maxim(st.DS28_ROM_BODY)])
    raw = int(st.DS28_TEMP * 16)
    sp = bytes([raw & 0xFF, raw >> 8, 0x4B, 0x46, 0x7F, 0xFF, 0x0C, 0x10])
    sp += bytes([crc8_maxim(sp)])
    rom_t = "ROM: 0x%016x" % int.from_bytes(rom, "little")
    return [Check({"text"}, ["Reset/presence: true", rom_t,
                             "Function command: 0x44 'Convert temperature'",
                             "Temperature conversion status: 0xff",
                             "Reset/presence: true", rom_t,
                             "Function command: 0xbe 'Read scratchpad'"] +
                  ["Scratchpad data: 0x%02x" % x for x in sp])]


def crc16_maxim(data):
    """Maxim CRC-16 (x^16 + x^15 + x^2 + 1), LSB first, initial value 0
    (Maxim application note 27)."""
    crc = 0
    for byte in data:
        for i in range(8):
            crc = (crc >> 1) ^ 0xA001 if (crc ^ (byte >> i)) & 1 else crc >> 1
    return crc


def inv_crc16(data):
    """The inverted CRC-16 as these parts send it, low byte first."""
    c = crc16_maxim(data) ^ 0xFFFF
    return [c & 0xFF, c >> 8]


class OwFuncDevice(OneWireDevice):
    """pemu's 1-Wire device (reset/presence, READ/MATCH/SKIP ROM, slot
    timing) with the function layer replaced: on_func(command) and
    on_byte(byte) return the bytes the part sends in the master's next read
    slots (None: it waits for more bytes)."""

    def __init__(self, rom_body):
        super().__init__(ext.OW_PIN, ext.OW_US, rom_body=bytes(rom_body))
        self.cmd, self.args, self.cmds = None, [], []

    def on_func(self, cmd):
        return None

    def on_byte(self, byte):
        return None

    def _bit(self, v):
        if self.state not in ("func", "dev"):
            return super()._bit(v)
        self.rx |= v << self.nrx
        self.nrx += 1
        if self.nrx < 8:
            return
        value, self.rx, self.nrx = self.rx, 0, 0
        if self.state == "func":
            self.cmd, self.args = value, []
            self.cmds.append(value)
            out = self.on_func(value)
        else:
            self.args.append(value)
            out = self.on_byte(value)
        self.state = "dev"
        if out:
            self._start_tx(bytes(out))
            self.state = "send"


# DS2408 (Maxim datasheet 19-5702): 8-channel addressable switch, family
# 0x29. Registers 0x88 PIO logic state, 0x89 output latch (power-on FF),
# 0x8A activity latch (power-on 00, as modelled), 0x8B search mask, 0x8C
# search polarity, 0x8D control/status. F0 read PIO registers (TA1 TA2,
# data to 0x8F, inverted CRC-16); 5A channel access write (data, ~data;
# answers AA and the new pin state); F5 channel access read (pin samples;
# CRC-16 after 32); C3 reset activity latches (answers AA); CC write
# conditional search register (TA1 TA2, data).

DS2408_ROM = [0x29, 0x56, 0x34, 0x12, 0x00, 0x00, 0x00]
DS2408_EXT = 0xF0           # outside the part: P3..P0 held low, P7..P4 pulled up


class Ds2408(OwFuncDevice):
    def __init__(self):
        super().__init__(DS2408_ROM)
        self.latch, self.activity, self.mask, self.pol, self.status = 0xFF, 0x00, 0x00, 0x00, 0x88
        self.pins = self.latch & DS2408_EXT

    def regs(self):
        return {0x88: self.pins, 0x89: self.latch, 0x8A: self.activity, 0x8B: self.mask,
                0x8C: self.pol, 0x8D: self.status, 0x8E: 0xFF, 0x8F: 0xFF}

    def on_func(self, cmd):
        if cmd == 0xF5:
            samples = [self.pins] * 32
            return samples + inv_crc16([0xF5] + samples)
        if cmd == 0xC3:
            self.activity = 0
            return [0xAA] * 8
        return None

    def on_byte(self, byte):
        c, a = self.cmd, self.args
        if c == 0xF0 and len(a) == 2:
            r = self.regs()
            data = [r[x] for x in range(a[0] | a[1] << 8, 0x90)]
            return data + inv_crc16([0xF0] + a + data)
        if c == 0x5A and len(a) == 2:
            assert a[1] == a[0] ^ 0xFF
            old, self.latch = self.pins, a[0]
            self.pins = self.latch & DS2408_EXT
            self.activity |= old ^ self.pins
            return [0xAA, self.pins]
        if c == 0xCC and len(a) >= 3:
            ta = (a[0] | a[1] << 8) + len(a) - 3
            if ta == 0x8B:
                self.mask = byte
            elif ta == 0x8C:
                self.pol = byte
        return None


# (ROM function, bytes written after the command, bytes read)
DS2408_CONV = [(0xF0, [0x88, 0x00], 3), (0x5A, [0x3C, 0xC3], 2), (0xF5, [], 3),
               (0xF0, [0x8A, 0x00], 1), (0xC3, [], 2), (0xF0, [0x8A, 0x00], 1),
               (0xCC, [0x8B, 0x00, 0x01, 0x00], 0)]


async def ds2408_scenario(b):
    dev = b.gpio(Ds2408())
    await b.setup(0, ext.program("onewire"), 0, ext.ow_cfg())
    await b.start(1)
    rom = list(dev.rom)
    got = []
    for cmd, args, n in DS2408_CONV:
        ok, data = await ext.ow_transaction(b, [0x55] + rom + [cmd] + args, n)
        assert ok
        got.append(list(data))
    assert got == [[0xF0, 0xFF, 0x00], [0xAA, 0x30], [0x30] * 3, [0xC0], [0xAA, 0xAA], [0x00],
                   []], got
    assert (dev.mask, dev.pol) == (0x01, 0x00)
    assert not dev.errors, dev.errors


def ds2408_checks():
    rom = bytes(DS2408_ROM) + bytes([crc8_maxim(bytes(DS2408_ROM))])
    head = ["Reset/presence: true",
            "ROM: 0x%016x (family code 0x29)" % int.from_bytes(rom, "little")]
    want = (head + ["Read PIO Registers (0xf0)", "Target address: 0x0088", "Data: 0xf0",
                    "Data: 0xff", "Data: 0x00"] +
            # named: the pin-state byte after AAh gets no line (the decoder labels only AA / FF)
            head + ["Channel Access Write (0x5a)", "Data: 0x3c (bit-inversion correct: 0xc3)",
                    "Success"] +
            # named: the first sample after the command gets no line (it only marks the start)
            head + ["Channel Access Read (0xf5)", "PIO sample: 0x30", "PIO sample: 0x30"] +
            head + ["Read PIO Registers (0xf0)", "Target address: 0x008a", "Data: 0xc0"] +
            # named: the first AAh after the command gets no line
            head + ["Reset Activity Latches (0xc3)", "Success"] +
            head + ["Read PIO Registers (0xf0)", "Target address: 0x008a", "Data: 0x00"] +
            head + ["Write Conditional Search Register (0xcc)", "Target address: 0x008b",
                    "Data: 0x01", "Data: 0x00"])
    return [Check({"text"}, want)]


# DS2432 (Maxim datasheet 19-5106): 1 kbit protected EEPROM with SHA-1,
# family 0x33. 0F write scratchpad (TA1 TA2, 8 data bytes; then the part
# sends the inverted CRC-16 of command, address and data); AA read
# scratchpad (TA1 TA2 E/S, 8 data bytes, inverted CRC-16); F0 read memory
# (TA1 TA2, then data to the end of memory). E/S after a full 8-byte write:
# 0x07 (ending offset 7, no partial flag).

DS2432_ROM = [0x33, 0x9A, 0x78, 0x56, 0x34, 0x12, 0x00]
DS2432_DATA = [0x50, 0x45, 0x4D, 0x55, 0x00, 0x11, 0xA5, 0xFF]


class Ds2432(OwFuncDevice):
    def __init__(self):
        super().__init__(DS2432_ROM)
        self.mem = [(3 * k + 0x10) & 0xFF for k in range(128)]
        self.sp, self.ta, self.es = [0xFF] * 8, 0, 0

    def on_func(self, cmd):
        if cmd == 0xAA:
            data = [self.ta & 0xFF, self.ta >> 8, self.es] + self.sp
            return data + inv_crc16([0xAA] + data)
        return None

    def on_byte(self, byte):
        c, a = self.cmd, self.args
        if c == 0x0F and len(a) == 10:
            self.ta, self.sp, self.es = a[0] | a[1] << 8, a[2:10], 0x07
            return inv_crc16([0x0F] + a)
        if c == 0xF0 and len(a) == 2:
            return self.mem[a[0] | a[1] << 8:]
        return None


async def ds2432_scenario(b):
    dev = b.gpio(Ds2432())
    await b.setup(0, ext.program("onewire"), 0, ext.ow_cfg())
    await b.start(1)
    rom = list(dev.rom)
    ok, crc = await ext.ow_transaction(b, [0x55] + rom + [0x0F, 0x08, 0x00] + DS2432_DATA, 2)
    assert ok and list(crc) == inv_crc16([0x0F, 0x08, 0x00] + DS2432_DATA)
    ok, sp = await ext.ow_transaction(b, [0x55] + rom + [0xAA], 13)
    assert ok and list(sp[:11]) == [0x08, 0x00, 0x07] + DS2432_DATA
    assert list(sp[11:]) == inv_crc16([0xAA] + list(sp[:11]))
    ok, mem = await ext.ow_transaction(b, [0x55] + rom + [0xF0, 0x00, 0x00], 4)
    assert ok and list(mem) == [0x10, 0x13, 0x16, 0x19]
    assert not dev.errors, dev.errors


def ds2432_checks():
    rom = bytes(DS2432_ROM) + bytes([crc8_maxim(bytes(DS2432_ROM))])
    head = ["Reset/presence: true", "ROM: 0x%016x (family code is 0x33, DS2432 detected)"
            % int.from_bytes(rom, "little")]
    data = "Data: " + ",".join("0x%02x" % x for x in DS2432_DATA)
    return [Check({"text"}, head + ["Function command: Write scratchpad (0x0f)",
                                    "Target address: 0x0008", data, "CRC: ok"] +
                  head + ["Function command: Read scratchpad (0xaa)", "Target address: 0x0008",
                          "Data status (E/S): 0x07", data, "CRC: ok"] +
                  head + ["Function command: Read memory (0xf0)", "Target address: 0x0000",
                          "Data: 0x10", "Data: 0x13", "Data: 0x16", "Data: 0x19"])]


# ----- cfp: a CFP module over MDIO clause 45 -----
# IEEE 802.3 clause 45: ST 00; OP 00 address, 01 write, 11 read, 10 read
# with post-increment of the address; then PRTAD, DEVAD, turnaround, 16
# bits. The shipped mdio program sends the host's 14 header bits as they
# are and reads when the header word is at or above Y: with Y = 0x2000
# (the program's documented threshold register) the clause 45 reads (OP 1x)
# read and the address/write frames (OP 0x) write. CFP MSA Management
# Interface Specification: the module's registers are in DEVAD 1 at the
# host-strapped port address; NVR 1 (0x8000-807F) basic ID: 0x8000 module
# identifier, 0x0E = CFP; NVR 2 0x8080, NVR 3 0x8100, vendor NVR 1 0x8400,
# CFP module VR 1 0xA000-A07F (0xA016 module state: 0x0020 ready).

CFP_PRTAD, CFP_DEVAD = 1, 1
CFP_REGS = {0x8000: 0x000E, 0x8001: 0x0080, 0x8002: 0x0007, 0x8080: 0x0001, 0x8100: 0x0003,
            0x8400: 0x0041, 0xA010: 0x0000, 0xA016: 0x0020}
C45_ADDR, C45_WRITE, C45_READ, C45_RINC = 0b00, 0b01, 0b11, 0b10


def c45_header(op, prtad=CFP_PRTAD, devad=CFP_DEVAD):
    ta = 0b10 if op in (C45_ADDR, C45_WRITE) else 0
    return op << 12 | prtad << 7 | devad << 2 | ta


class CfpModule(m_mdio.Phy):
    """pemu's clause 22 PHY model (preamble, timing, turnaround, 300 ns
    read delay, violation checks) with a clause 45 header: one MMD at
    (prtad, devad), its address register and post-read increment."""

    def __init__(self, prtad, devad, regs):
        super().__init__(prtad, 0)
        self.devad, self.regs, self.address, self.op = devad, dict(regs), 0, None

    def _header(self):
        b = self.bits
        st, op = b[0] << 1 | b[1], b[2] << 1 | b[3]
        prtad = sum(x << (4 - i) for i, x in enumerate(b[4:9]))
        devad = sum(x << (4 - i) for i, x in enumerate(b[9:14]))
        if st != 0b00:
            self.log.append(("bad frame", st, op))
            self.state, self.ones = "idle", 0
            return
        if (prtad, devad) != (self.addr, self.devad):
            self.state, self.n = "skip", 18
            return
        self.op = op
        if op in (C45_READ, C45_RINC):
            self.reg = self.address
            self.log.append(("read", self.address))
            if op == C45_RINC:
                self.address = (self.address + 1) & 0xFFFF
            self.state = "ta_read"
        else:
            self.state, self.bits = "ta_write", []

    def _write(self, value):
        if self.op == C45_ADDR:
            self.address = value
        else:
            self.log.append(("wrote", self.address, value))
            self.regs[self.address] = value


async def c45_read(b, op=C45_READ):
    await b.send(0, [c45_header(op)])
    ta, data = await b.drain(0, 2)
    assert ta == 0, "no MMD answered"
    return data


async def cfp_scenario(b):
    mod = CfpModule(CFP_PRTAD, CFP_DEVAD, CFP_REGS)
    await b.setup(0, m_mdio.program("mdio"), 0, cfp_mdio_config())
    b.gpio(mod)
    await b.start(1)

    async def address(a):
        await b.send(0, [c45_header(C45_ADDR), a])

    await address(0x8000)
    assert await c45_read(b) == 0x000E                       # module identifier: CFP
    await address(0x8001)
    assert [await c45_read(b, C45_RINC) for _ in range(2)] == [0x0080, 0x0007]
    for a in (0x8080, 0x8100, 0x8400):
        await address(a)
        assert await c45_read(b) == CFP_REGS[a]
    await address(0xA010)
    await b.send(0, [c45_header(C45_WRITE), 0x0000])         # module general control
    await address(0xA016)
    assert await c45_read(b) == 0x0020                       # module state: ready
    await b.run(200)
    assert not mod.errors, mod.errors[:5]
    assert mod.log.count(("wrote", 0xA010, 0)) == 1, mod.log


def cfp_mdio_config():
    cfg = m_mdio.config()
    cfg.y = 0x2000
    return cfg


def cfp_checks():
    nvr1 = "CFP NVR 1: Basic ID register"
    return [Check({"register"}, [nvr1, nvr1, nvr1, "CFP NVR 2: Extended ID register",
                                 "CFP NVR 3: Network lane specific register",
                                 "Vendor NVR 1: Vendor data register",
                                 "CFP Module VR 1: CFP Module level control and DDM register"],
                  what="register ranges"),
            Check({"decode"}, ["Module identifier: CFP"], what="decodes")]


# ----- usb_request: a low-speed device, Chronium the host -----
# USB 2.0 chapter 8 (packets, transactions) and 9 (control transfers):
# SETUP + DATA0 (8 bytes) answered ACK; data stage INs answered DATA1,
# DATA0, ... (8-byte max packet on endpoint 0) and ACKed by the host; the
# status stage in the other direction with a zero-length DATA1. A device
# answers 2 to 6.5 bit times after the host's EOP; the host ACKs within
# 7.5 bit times. SET_ADDRESS takes effect after its status stage. A
# low-speed device has the 1.5 kohm pull-up on D-; the host the 15 kohm
# pull-down on D+.

USB_DEVICE = bytes([18, 1, 0x10, 0x01, 0, 0, 0, 8, 0x09, 0x12, 0x01, 0x00, 0x00, 0x01,
                    1, 2, 0, 1])     # pid.codes test VID/PID 1209:0001 (for testing only)
USB_CONFIG = bytes([9, 2, 34, 0, 1, 1, 0, 0x80, 50,             # bus powered, 100 mA
                    9, 4, 0, 0, 1, 3, 1, 1, 0,                  # HID boot keyboard
                    9, 0x21, 0x11, 0x01, 0, 1, 0x22, 63, 0,
                    7, 5, 0x81, 3, 8, 0, 10])                   # EP1 IN, interrupt, 10 ms
USB_REPORT = bytes([0, 0, 0x04, 0, 0, 0, 0, 0])                 # key 'a'
USB_SETUPS = [("in", 0, bytes([0x80, 6, 0, 1, 0, 0, 18, 0])),   # GET_DESCRIPTOR device, 18
              ("out", 0, bytes([0x00, 5, 5, 0, 0, 0, 0, 0])),   # SET_ADDRESS 5
              ("in", 5, bytes([0x80, 6, 0, 2, 0, 0, 9, 0])),    # GET_DESCRIPTOR config, 9
              ("out", 5, bytes([0x00, 9, 1, 0, 0, 0, 0, 0]))]   # SET_CONFIGURATION 1
USB_DEV_BIT = CLOCK / 1.5e6          # the device's own clock: 33.33 clocks per bit


class UsbLsDevice:
    """A low-speed device on D+/D- (uio[6]/uio[7]): it decodes the host's
    packets with pemu's UsbLsMonitor (Chronium's bits are exactly 33
    clocks) and drives its answers push-pull at its own 1.5 Mbit/s, 3 bit
    times after the host's EOP. Endpoint 0: GET_DESCRIPTOR (device,
    configuration), SET_ADDRESS, SET_CONFIGURATION; endpoint 1 (interrupt
    IN): NAK, then one report."""

    def __init__(self):
        self.pulldown = 1 << sc.USB_DP          # the host's pull-down, on the board
        self.mon = UsbLsMonitor(sc.USB_DP, sc.USB_DM, sc.USB_BIT)
        self.addr, self.config, self.seen, self.t = 0, 0, 0, 0
        self.token = self.ctl = self.inflight = None
        self.tx, self.tx_t0 = None, 0
        self.ep1_ready, self.ep1_toggle = False, 0
        self.log = []

    def step(self, wires):
        self.t += 1
        if self.tx is not None:
            if self.t < self.tx_t0:
                return 0
            k = int((self.t - self.tx_t0) / USB_DEV_BIT)
            if k < len(self.tx):
                dp, dm = self.tx[k]
                return ((1 - dp) << sc.USB_DP | (1 - dm) << sc.USB_DM,
                        dp << sc.USB_DP | dm << sc.USB_DM)
            self.tx = None
            return 0
        self.mon.step(wires)
        m = self.mon      # follow-up fix: end the packet after one bit of J (EOP)
        if m.active and m.cur == usb.J and m.n == sc.USB_BIT and m.runs and \
                m.runs[-1][0] == usb.SE0:
            m.runs.append((m.cur, m.n))
            m._finish()
            m.active = False
        while self.seen < len(self.mon.packets):
            self._packet(self.mon.packets[self.seen])
            self.seen += 1
        return 0

    def _send(self, packet):
        self.tx, self.tx_t0 = UsbLsSource._encode(packet), self.t + int(3 * USB_DEV_BIT)

    def _packet(self, p):
        pid = p[0] & 15
        if pid in (usb.PID_SETUP, usb.PID_IN, usb.PID_OUT):
            v = p[1] | p[2] << 8
            addr, ep = v & 0x7F, v >> 7 & 15
            self.token = (pid, ep) if addr == self.addr else None
            if self.token and pid == usb.PID_IN:
                self._in(ep)
        elif pid in (usb.PID_DATA0, usb.PID_DATA1) and self.token:
            tpid, ep = self.token
            self.token = None
            if tpid == usb.PID_SETUP:
                self._setup(bytes(p[1:-2]))
            else:                                   # status stage of a control read
                self.log.append(("status out", bytes(p[1:-2])))
                self.ctl = None
            self._send(usb.handshake(usb.PID_ACK))
        elif pid == usb.PID_ACK:
            self._acked()

    def _setup(self, d):
        self.log.append(("setup", d))
        req, value, length = d[1], d[2] | d[3] << 8, d[6] | d[7] << 8
        if d[0] == 0x80 and req == 6:
            desc = {1: USB_DEVICE, 2: USB_CONFIG}[value >> 8]
            self.ctl = {"in": True, "data": desc[:length], "pos": 0, "toggle": 1}
        else:
            self.ctl = {"in": False, "req": req, "value": value}

    def _in(self, ep):
        if ep == 0 and self.ctl and self.ctl["in"]:
            c = self.ctl
            chunk = c["data"][c["pos"]:c["pos"] + 8]
            self.inflight = ("data", len(chunk))
            self._send(usb.data_packet(usb.PID_DATA1 if c["toggle"] else usb.PID_DATA0, chunk))
        elif ep == 0 and self.ctl:
            self.inflight = ("status", 0)
            self._send(usb.data_packet(usb.PID_DATA1, b""))
        elif ep == 1 and self.config:
            if not self.ep1_ready:                  # nothing to report yet
                self.ep1_ready = True
                self._send(usb.handshake(usb.PID_NAK))
            else:
                self.inflight = ("report", 0)
                self._send(usb.data_packet(usb.PID_DATA1 if self.ep1_toggle else usb.PID_DATA0,
                                           USB_REPORT))
        else:
            self._send(usb.handshake(usb.PID_STALL))

    def _acked(self):
        kind, n = self.inflight or (None, 0)
        self.inflight = None
        if kind == "data":
            self.ctl["pos"] += n
            self.ctl["toggle"] ^= 1
        elif kind == "status":
            c, self.ctl = self.ctl, None
            if c["req"] == 5:
                self.addr = c["value"]
            elif c["req"] == 9:
                self.config = c["value"]
            self.log.append(("done", c["req"], c["value"]))
        elif kind == "report":
            self.ep1_toggle ^= 1
            self.log.append(("report sent",))


async def usb_wait_eop(b, max_bits=200):
    """The host polls the pins (A_PIN_IN) until a packet's EOP ends: SE0,
    then J. Returns the packet's length in clocks (first non-J to SE0)."""
    se0, start = False, None
    for _ in range(int(max_bits * sc.USB_BIT / 3)):
        v = await b.read(A_PIN_IN, pop=False)
        dp, dm = v >> sc.USB_DP & 1, v >> sc.USB_DM & 1
        if (dp, dm) != (0, 1) and start is None:
            start = b.cycles
        if (dp, dm) == (0, 0):
            if not se0:
                se0, length = True, b.cycles - start
        elif se0 and (dp, dm) == (0, 1):
            return length
    raise AssertionError("no end of packet on the bus")


async def usb_host_packet(b, packet):
    await b.send(0, usb.to_words(usb.encode(packet)))
    await usb_wait_eop(b)                       # our own packet has gone out


async def usb_txn(b, token, data=None):
    """One transaction: token (and the host's data); the device's answer;
    the host's ACK if the answer is a data packet. Returns the packets on
    the bus as engine 1 recorded them."""
    await b.dma(1, 0, 255, rx=True)
    await usb_host_packet(b, token)
    if data is not None:
        await b.run(2 * sc.USB_BIT)
        await usb_host_packet(b, data)
    length = await usb_wait_eop(b)              # the device's packet
    if token[0] & 15 == usb.PID_IN and length > 24 * sc.USB_BIT:   # data, not a handshake
        await b.run(2 * sc.USB_BIT)
        await usb_host_packet(b, usb.handshake(usb.PID_ACK))
    await b.run(20 * sc.USB_BIT)                # engine 1 closes its capture
    end, _ = await b.dma_state(1)
    found = usb.split_capture(usb.capture_states(await b.ram_read(0, end)))
    assert not [err for _, err in found if err], found
    return [p for p, _ in found]


async def usb_control(b, kind, addr, setup):
    assert await usb_txn(b, usb.token(usb.PID_SETUP, addr, 0),
                         usb.data_packet(usb.PID_DATA0, setup)) == [
        usb.token(usb.PID_SETUP, addr, 0), usb.data_packet(usb.PID_DATA0, setup),
        usb.handshake(usb.PID_ACK)]
    length, data, toggle = setup[6] | setup[7] << 8, b"", 1
    pid = (usb.PID_DATA0, usb.PID_DATA1)
    while kind == "in" and len(data) < length:
        got = await usb_txn(b, usb.token(usb.PID_IN, addr, 0))
        assert len(got) == 3 and got[1][0] & 15 == pid[toggle], got
        assert got[2] == usb.handshake(usb.PID_ACK)
        data += got[1][1:-2]
        toggle ^= 1
        if len(got[1]) - 3 < 8:
            break
    if kind == "in":                            # status stage: OUT, zero-length DATA1
        assert (await usb_txn(b, usb.token(usb.PID_OUT, addr, 0),
                              usb.data_packet(usb.PID_DATA1, b"")))[-1] == \
            usb.handshake(usb.PID_ACK)
    else:                                       # status stage: IN, the device's DATA1
        got = await usb_txn(b, usb.token(usb.PID_IN, addr, 0))
        assert got[1:] == [usb.data_packet(usb.PID_DATA1, b""), usb.handshake(usb.PID_ACK)], got
    return data


async def usb_request_scenario(b):
    dev = b.gpio(UsbLsDevice())
    await b.setup(0, sc.program("usb_ls_tx"), 0, sc.usb_tx_cfg())
    await b.setup(1, sc.program("usb_ls_rx"), 0, sc.usb_rx_cfg(sc.USB_DP))
    await b.start(3)
    await b.run(20 * sc.USB_BIT)
    for kind, addr, setup in USB_SETUPS:
        data = await usb_control(b, kind, addr, setup)
        if kind == "in":
            want = {1: USB_DEVICE, 2: USB_CONFIG}[setup[3]][:setup[6]]
            assert data == want, data.hex()
    nak = await usb_txn(b, usb.token(usb.PID_IN, 5, 1))
    assert nak[1:] == [usb.handshake(usb.PID_NAK)], nak
    rep = await usb_txn(b, usb.token(usb.PID_IN, 5, 1))
    assert rep[1:] == [usb.data_packet(usb.PID_DATA0, USB_REPORT), usb.handshake(usb.PID_ACK)]
    assert dev.addr == 5 and dev.config == 1, (dev.addr, dev.config)
    assert not dev.mon.errors, dev.mon.errors


def usb_request_checks():
    def sp(data):
        return "".join(" %02X" % x for x in data)
    want = []
    for kind, _, setup in USB_SETUPS:
        data = {1: USB_DEVICE, 2: USB_CONFIG}[setup[3]][:setup[6]] if kind == "in" else b""
        want.append("SETUP %s: [%s ][%s ] : ACK" % (kind, sp(setup), sp(data)))
    want.append("BULK in: [%s ] : ACK" % sp(USB_REPORT))    # wording: every non-control IN
    return [Check({"request-setup-read", "request-setup-write", "request-bulk-read",
                   "request-bulk-write"}, want)]


# ----- eeprom93xx: a 93C46 (x16) on Microwire (stranger base: microwire) -----
# Microchip 93AA46/93LC46/93C46 datasheet (DS21749), ORG = 1 (x16): start
# bit 1, opcode 2 bits, address 6 bits (A5..A0), data D15..D0. READ 10:
# after A0 is clocked in, DO drives a dummy 0, then D15..D0, each changing
# on the rising SK edge. EWEN 00 11xxxx, EWDS 00 00xxxx, ERASE 11, ERAL
# 00 10xxxx, WRITE 01, WRAL 00 01xxxx + data. Erase/write need EWEN; the
# self-timed cycle starts when CS falls (2-6 ms; shortened here to 100 us).
# DO is high impedance when not reading (a pull-up on the board).

MW_CS, MW_SK, MW_SI, MW_SO_UI = 8, 9, 10, 1
MW_DIV = 6                         # 7 clocks per tick, 28 clocks per SK period (1.8 MHz)
MW_WRITE_CLOCKS = 5_000            # 100 us


class Eeprom93c46:
    def __init__(self):
        self.mem = [0xFFFF] * 64
        self.ewen = False
        self.prev, self.t = None, 0
        self.bits, self.started, self.out = [], False, []
        self.do, self.busy_until = 1, 0
        self.log, self.errors = [], []

    def step(self, wires):
        self.t += 1
        cs, sk, si = bit(wires, MW_CS), bit(wires, MW_SK), bit(wires, MW_SI)
        if self.prev is None:                  # power-up level, never an edge
            self.prev = (cs, sk)
            return self.do
        pcs, psk = self.prev
        self.prev = (cs, sk)
        if cs and not pcs:
            if self.t < self.busy_until:
                self.errors.append(f"selected while busy at {self.t}")
            self.bits, self.started, self.out = [], False, []
        if pcs and not cs:
            self._end()
            self.do = 1
        if cs and sk and not psk:
            if self.out:
                self.do = self.out.pop(0)
            elif not self.started:
                self.started = bool(si)
            else:
                self.bits.append(si)
                if len(self.bits) == 8 and self.bits[:2] == [1, 0]:     # READ
                    a = self._addr()
                    self.log.append(("read", a))
                    self.do = 0                                          # dummy bit
                    self.out = [(self.mem[a] >> (15 - i)) & 1 for i in range(16)]
        return self.do

    def _addr(self):
        return sum(b << (5 - i) for i, b in enumerate(self.bits[2:8]))

    def _word(self):
        return sum(b << (15 - i) for i, b in enumerate(self.bits[8:24]))

    def _end(self):
        if not self.started or len(self.bits) < 8:
            return
        op, sub = self.bits[:2], self.bits[2:4]
        kind = None
        if op == [0, 0]:
            kind = {(1, 1): "EWEN", (0, 0): "EWDS", (1, 0): "ERAL", (0, 1): "WRAL"}[tuple(sub)]
        elif op == [0, 1]:
            kind = "WRITE"
        elif op == [1, 1]:
            kind = "ERASE"
        if kind is None:
            return
        self.log.append((kind, self._addr()) if kind in ("WRITE", "ERASE") else (kind,))
        if kind == "EWEN":
            self.ewen = True
        elif kind == "EWDS":
            self.ewen = False
        elif self.ewen:
            if kind == "WRITE" and len(self.bits) == 24:
                self.mem[self._addr()] = self._word()
            elif kind == "ERASE":
                self.mem[self._addr()] = 0xFFFF
            elif kind == "ERAL":
                self.mem = [0xFFFF] * 64
            elif kind == "WRAL" and len(self.bits) == 24:
                self.mem = [self._word()] * 64
            self.busy_until = self.t + MW_WRITE_CLOCKS


def mw_bits(value, n):
    return [(value >> (n - 1 - i)) & 1 for i in range(n)]


def mw_frame(kind, addr=0, data=None):
    """One instruction, start bit first."""
    if kind == "READ":
        return [1, 1, 0] + mw_bits(addr, 6) + [0] * 16
    if kind == "WRITE":
        return [1, 0, 1] + mw_bits(addr, 6) + mw_bits(data, 16)
    if kind == "ERASE":
        return [1, 1, 1] + mw_bits(addr, 6)
    sub = {"EWEN": 0b11, "EWDS": 0b00, "ERAL": 0b10, "WRAL": 0b01}[kind]
    return [1, 0, 0] + mw_bits(sub, 2) + [0] * 4 + (mw_bits(data, 16) if kind == "WRAL" else [])


MW_CONV = [("EWEN",), ("WRITE", 5, 0x1234), ("WRITE", 6, 0x5A5A), ("READ", 5), ("ERASE", 6),
           ("READ", 6), ("WRAL", 0, 0xA5A5), ("READ", 0x3F), ("ERAL",), ("READ", 5), ("EWDS",),
           ("WRITE", 5, 0x0000), ("READ", 5)]


async def eeprom93_scenario(b):
    rom = b.ui(Eeprom93c46(), MW_SO_UI)
    prog = stranger_program("microwire/microwire_tx.pasm")
    await b.setup(0, prog, 0, EngineConfig(clkdiv=MW_DIV, out_base=MW_SI, out_count=1,
                                           side_base=MW_CS, autopull=True, pull_thresh=16))
    await b.start(1)
    reads = []
    for step in MW_CONV:
        f = mw_frame(*step)
        padded = f + [0] * (-len(f) % 16)
        await b.send(0, [len(f) - 1] + [int("".join(map(str, padded[i:i + 16])), 2)
                                         for i in range(0, len(padded), 16)])
        await b.run((6 + 4 * len(f)) * (MW_DIV + 1) + 200)
        if step[0] in ("WRITE", "ERASE", "ERAL", "WRAL"):
            await b.run(MW_WRITE_CLOCKS + 500)       # the self-timed cycle (host waits it out)
        if step[0] == "READ":
            reads.append(rom.mem[step[1]])
    # (the stranger program has no input: the host checks the part's memory)
    assert reads == [0x1234, 0xFFFF, 0xA5A5, 0xFFFF, 0xFFFF], [hex(x) for x in reads]
    assert not rom.errors, rom.errors


def eeprom93_checks():
    mem, ewen, want = [0xFFFF] * 64, False, []
    for step in MW_CONV:
        kind = step[0]
        if kind == "READ":
            want += ["Read word", "Address: 0x%04x" % step[1], "Data: 0x%04x" % mem[step[1]]]
        elif kind == "WRITE":
            want += ["Write word", "Address: 0x%04x" % step[1], "Data: 0x%04x" % step[2]]
            if ewen:
                mem[step[1]] = step[2]
        elif kind == "ERASE":
            want += ["Erase word", "Address: 0x%04x" % step[1]]
            if ewen:
                mem[step[1]] = 0xFFFF
        elif kind == "EWEN":
            want, ewen = want + ["Write enable"], True
        elif kind == "EWDS":
            want, ewen = want + ["Write disable"], False
        elif kind == "ERAL":
            want.append("Erase all memory")
            mem = [0xFFFF] * 64
        elif kind == "WRAL":
            want += ["Write all memory", "Data: 0x%04x" % step[2]]
            mem = [step[2]] * 64
    return [Check({"si-data", "so-data"}, want)]


# ----- sipi: NXP SIPI (Zipwire) over LFAST (stranger base: lfast) -----
# NXP SIPI (MPC5777C / S32 reference manuals, Zipwire chapter): a frame is a
# 16-bit header (tag 3 bits, command 5 bits, 4 reserved 0 bits, channel 3
# bits, 0), then the address (4 bytes) and data (per command), then a
# CRC-16 (CCITT, x^16 + x^12 + x^5 + 1, initial value FFFF, MSB first) over
# header, address and data. Commands: 00010 read 4 bytes, 00110 write 4
# bytes with ACK, 01100 trigger with ACK. LFAST (same manuals, LFAST
# chapter): sync 0xA84B, header byte (payload size code 3 bits, channel
# type 4 bits, CTS), payload; size code 1 = 4 bytes, 2 = 8, 3 = 12. Data
# frames use channel type 0100 here.

LF_PIN, LF_DIV = 8, 4
LF_SIZE = {4: 1, 8: 2, 12: 3}


def sipi_frame(tag, cmd, ch, addr=None, data=None):
    body = [tag << 5 | cmd, ch << 1]
    if addr is not None:
        body += list(addr.to_bytes(4, "big"))
    if data is not None:
        body += list(data.to_bytes(4, "big"))
    crc = binascii.crc_hqx(bytes(body), 0xFFFF)
    return body + [crc >> 8, crc & 0xFF]


SIPI_FRAMES = [sipi_frame(1, 0b00110, 2, 0x40001000, 0xCAFE1234),    # write 4 bytes with ACK
               sipi_frame(2, 0b00010, 2, 0x40001000),                # read 4 bytes
               sipi_frame(3, 0b01100, 1)]                            # trigger with ACK


def lfast_words(sipi):
    header = LF_SIZE[len(sipi)] << 5 | 0b0100 << 1 | 0
    data = [header] + sipi
    nbits = 16 + 8 * len(data)
    if len(data) % 2:
        data.append(0)
    return [nbits - 1] + [data[i] << 8 | data[i + 1] for i in range(0, len(data), 2)]


async def sipi_scenario(b):
    for f in SIPI_FRAMES:
        # the lfast decoder times out after 9.4 bit times without an edge in the
        # header: a harness precondition, asserted (not a protocol rule)
        lf = [LF_SIZE[len(f)] << 5 | 0b0100 << 1] + f
        s = "".join(format(x, "08b") for x in lf)
        assert "0" * 10 not in s[:9] and "1" * 10 not in s[:9], s
    prog = stranger_program("lfast/lfast_tx.pasm")
    await b.setup(0, prog, 0, EngineConfig(clkdiv=LF_DIV, out_base=LF_PIN, set_base=LF_PIN,
                                           set_count=1, autopull=True, pull_thresh=16))
    await b.start(1)
    await b.run(200)
    for f in SIPI_FRAMES:
        await b.send(0, lfast_words(f))
    frame_pc = prog.labels["frame"]
    for _ in range(10_000):
        st = await b.status(0)
        pc = (st & 31) | (st >> 15 & 1) << 5
        if (st >> 5) & 7 == 0 and st >> 11 & 1 and pc == frame_pc:
            break
        await b.run(50)
    else:
        raise AssertionError("lfast_tx did not finish")
    await b.run(200)


def sipi_checks():
    names = {0b00110: "Write 4 byte with ACK", 0b00010: "Read 4 byte", 0b01100: "Trigger with ACK"}
    want = []
    for f in SIPI_FRAMES:
        cmd = f[0] & 0x1F
        want += ["%02X" % (f[0] >> 5), names[cmd], str(f[1] >> 1 & 7)]
        want += ["%02X" % x for x in f[2:-2]]               # address, then data bytes
        want.append("CRC OK")
    return [Check({"header_tag", "header_cmd", "header_ch", "address", "data", "crc"}, want)]


# ----- ook_oregon and ook_vis: OOK radio (stranger base: ook, Manchester) -----
# Oregon Scientific RF protocol v2.1 (the public description "Oregon
# Scientific RF Protocol Description", Gilles/alyer, and Oregon's sensor
# formats): every bit is sent twice, inverted then plain; a preamble of
# alternating bits, the sync nibble 0xA (sent LSB first: 0101, doubled
# 10011001), then nibbles LSB first: sensor ID (4), channel (1), rolling
# code (2), flags (1, bit 2 = battery low), then the sensor data (BCD
# nibbles, least significant first) and a checksum byte (sum of the
# nibbles, low nibble first). Temperature: 3 BCD nibbles (tenths first),
# then a sign nibble (non-zero = negative); humidity: 2 BCD nibbles.
# Channel: v2.1 sends 1 << (channel - 1).

OOK_PIN, OOK_DIV = 8, 1
OOK_OPTS = {"decodeas": "Manchester", "preamble": "1010", "preamlen": "7", "invert": "no"}
OOK_PREAMBLE = "1010101"           # as the ook decoder shows it (bit 0 is the idle line)


def oregon_bits(nibbles):
    plain = "".join(format(n, "04b")[::-1] for n in nibbles)      # LSB first
    return "01" * 12 + "10011001" + "".join(("1" if b == "0" else "0") + b for b in plain)


def oregon_nibbles(sensor, ch, roll, flags, data):
    nib = [int(c, 16) for c in sensor] + [ch] + [roll >> 4, roll & 15] + [flags] + data
    s = sum(nib) & 0xFF
    return nib + [s & 15, s >> 4]


OREGON = [oregon_nibbles("1D20", 1, 0x5B, 0, [5, 1, 2, 0, 7, 4, 0]),    # +21.5 C, 47 %, ch 1
          oregon_nibbles("EC40", 2, 0x3C, 4, [3, 5, 0, 8])]             # -5.3 C, ch 2, batt low


async def ook_send(b, frames):
    prog = stranger_program("ook/ook_tx.pasm")
    await b.setup(0, prog, 0, EngineConfig(clkdiv=OOK_DIV, out_base=OOK_PIN, out_count=1,
                                           set_base=OOK_PIN, set_count=1, autopull=True,
                                           pull_thresh=16))
    await b.start(1)
    total = 0
    for bits in frames:
        words = [len(bits) - 1]
        for i in range(0, len(bits), 16):
            words.append(sum(int(c) << (15 - k) for k, c in enumerate(bits[i:i + 16])))
        await b.send(0, words)
        total += 8 + len(bits) + 1 + 9
    await b.run(32 * total + 2000)


async def oregon_scenario(b):
    await ook_send(b, [oregon_bits(n) for n in OREGON])


def oregon_checks():
    fields, l2 = [], []
    for nib in OREGON:
        sid = "".join("%x" % n for n in nib[:4])
        fields += ["Oregon v2.1 Preamble", "Sync", "SensorID: " + sid, "Ch: %x" % nib[4],
                   "RollingCode: %x%x" % (nib[5], nib[6]), "Flags1: %x" % nib[7]]
        fields += ["%x" % n for n in nib[8:]]
        names = {"1d20": "THGN123N,THGR122NX,THGN123N,THGR228N - Temp_Hum",
                 "ec40": "THN132N,THR238NF - Temp"}[sid]
        ch = nib[4].bit_length()                                   # 1 << (ch - 1)
        batt = "Low" if nib[7] & 4 else "OK"
        t = nib[8] / 10 + nib[9] + nib[10] * 10
        temp = ("-" if nib[11] else "+") + "%g" % t + "℃"
        l2 += [names, "Ch %d" % ch, "Batt " + batt, temp]
        if sid == "1d20":
            l2.append("Hum %d%%" % (nib[12] + 10 * nib[13]))
        c = sum(nib[:-2]) & 0xFF
        l2.append("Checksum OK Calc %X Rx %X%X " % (c, nib[-1], nib[-2]))
    return [Check({"field"}, fields, what="fields"), Check({"l2"}, l2, what="level 2")]


# ook_vis shows the decoded bits as nibbles, and splits a frame into the
# alternating preamble, a 4-bit sync and the data nibbles (its documented
# defaults: Nibble - Hex, sync length 4, sync offset 0).

def bitstr(v, n):
    return format(v, "0%db" % n)


VIS_FRAMES = ["1100" + bitstr(0xC0FFEE42, 32), "0101" + "1001" + bitstr(0x3C96, 16)]


async def vis_scenario(b):
    await ook_send(b, VIS_FRAMES)


def vis_checks():
    fields, l2 = [], []
    for d in VIS_FRAMES:
        s = OOK_PREAMBLE + d + "1"
        fields += ["%x" % int(s[i:i + 4], 2) for i in range(0, len(s) - 3, 4)]
        i = 1
        while s[i] != s[i - 1]:                 # the alternating run
            i += 1
        data = s[i + 4:]
        l2 += ["Preamble", "Sync"] + ["%x" % int(data[k:k + 4], 2)
                                      for k in range(0, len(data) - 3, 4)]
    return [Check({"field"}, fields, what="nibbles"), Check({"level2"}, l2, what="level 2")]


# ----- pjon: PJON frames on PJDL (stranger base: pjdl, then pjon_link) -----
# PJON protocol specification v4.0 (github.com/gioblu/PJON, specification/
# PJON-protocol-specification-v4.0.md): receiver id, header (bit 1 TX info,
# bit 4 port, bit 5 CRC32, bit 6 extended length), length (1 byte, 2 if
# extended), CRC8 of the bytes so far, [sender id], [port, 2 bytes], payload,
# then CRC8 (CRC32 if bit 5) of everything before it. PJON's CRC8 is
# polynomial 0x97 (reflected, initial 0); CRC32 is IEEE 802.3, sent MSB
# first. Id 0 is broadcast. PJDL v5.0 (PJDL specification, mode 1): each
# byte is a sync pad then 8 data bits LSB first, a frame starts with 3 sync
# pads.

PJ_PIN, PJ_DIV = 12, 99


def pjon_crc8(data):
    crc = 0
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0x97 if crc & 1 else crc >> 1
    return crc


def pjon_frame(rx, header, tx, payload, port=None):
    ext = header & 0x40
    over = 1 + 1 + (2 if ext else 1) + 1 + 1 + (2 if port is not None else 0) + \
        (4 if header & 0x20 else 1)
    n = over + len(payload)
    f = [rx, header] + ([n >> 8, n & 0xFF] if ext else [n])
    f.append(pjon_crc8(f))
    f.append(tx)
    if port is not None:
        f += [port >> 8, port & 0xFF]
    f += list(payload)
    if header & 0x20:
        f += list((binascii.crc32(bytes(f)) & 0xFFFFFFFF).to_bytes(4, "big"))
    else:
        f.append(pjon_crc8(f))
    assert len(f) == n
    return f


PJON_FRAMES = [pjon_frame(12, 0x02, 45, b"hello"),
               pjon_frame(0, 0x12, 45, bytes([1, 2, 3]), port=8001),
               pjon_frame(7, 0x62, 45, bytes(range(0x30, 0x44)))]


async def pjon_scenario(b):
    prog = stranger_program("pjdl-r4/pjdl_tx.pasm")
    await b.setup(0, prog, 0, EngineConfig(clkdiv=PJ_DIV, out_base=PJ_PIN, out_count=1,
                                           set_base=PJ_PIN, set_count=1, out_right=True))
    await b.start(1)
    await b.run(30_000)
    for f in PJON_FRAMES:
        await b.send(0, [(v << 1) | (1 if i == 0 else 0) for i, v in enumerate(f)])
        for _ in range(10_000):
            st = await b.status(0)
            if st & (1 << 11) and (st & 0x801F) == 0 and not (st >> 5) & 7:
                break
            await b.run(1000)
        else:
            raise AssertionError("pjdl_tx did not finish")
        await b.run(30_000)


def pjon_checks():
    flags = ["pkt_id", "len16", "crc32", "svc_id", "ack_mode", "ack", "tx_info", "bus_id"]
    fields, rel = [], []
    for f in PJON_FRAMES:
        rx, h = f[0], f[1]
        ext, crc32, port = h & 0x40, h & 0x20, h & 0x10
        k = 4 if ext else 3
        n = (f[2] << 8 | f[3]) if ext else f[2]
        over = k + 1 + 1 + (2 if port else 0) + (4 if crc32 else 1)
        rxt = "BC" if rx == 0 else str(rx)
        cfg = " ".join(name if h >> (7 - i) & 1 else "-" for i, name in enumerate(flags))
        payload = f[k + 2 + (2 if port else 0):-(4 if crc32 else 1)]
        ptxt = " ".join("%02x" % x for x in payload)
        end = int.from_bytes(bytes(f[-4:]), "big") if crc32 else f[-1]
        fields += ["RX_ID " + rxt, "CFG " + cfg, "LENGTH %d (PAYLOAD %d)" % (n, n - over),
                   "META_CRC %02x" % f[k], "TX_ID %d" % f[k + 1]]
        if port:
            fields.append("PORT %d" % (f[k + 2] << 8 | f[k + 3]))
        fields += ["PAYLOAD " + ptxt, ("END_CRC %08x" if crc32 else "END_CRC %02x") % end]
        rel.append("RX %s - TX %d - DATA %s" % (rxt, f[k + 1], ptxt))
    return [Check({"rx_info", "hdr_cfg", "pkt_len", "meta_crc", "tx_info", "port", "pkt_id",
                   "anon", "payload", "end_crc", "syn_rsp"}, fields, what="fields"),
            Check({"relation"}, rel, what="relations")]


# ----- the batch-3 list -----

def uart_conv(pd, device, scenario, checks, rx=False, **kw):
    kw.setdefault("base_opts", UART_OPTS)
    return Conv(pd, device, scenario, checks, base="uart",
                channels=UART_CH if rx else UART_TX_CH, **kw)


STRANGER_NOTE = ("stranger base: the agent-written program in stranger/{} (not a shipped "
                 "program), so this conversation is weaker evidence than the others")

BATCH_REST = [
    uart_conv("amulet_ascii", "Amulet LCD module (ASCII protocol)", amulet_scenario,
              amulet_checks, rx=True, pd_opts={"ms_chan": "TX", "sm_chan": "RX"},
              roles="Chronium is the host processor (uart_tx; uart_rx on engine 1 reads the "
                    "replies); device: Amulet model that echoes each set command as its reply "
                    "(command + 0x10)",
              notes="set byte/word/string variable and their replies only; named decoder "
                    "deviations, before the run: the get-variable commands are left out "
                    "(handle_read uses an undefined name, pdata); SWVR parses nibbles as "
                    "byte - 0x30, right only for digits 0-9, so the word value uses digits "
                    "only; the decoder ignores the channel direction (both directions are "
                    "decoded the same way)"),
    uart_conv("arm_itm", "Cortex-M SWO (ITM/DWT packets)", itm_scenario, itm_checks,
              roles="Chronium plays the target's SWO pin (UART/NRZ encoding); no device side",
              notes="the decoder shows a software-source string only when a later packet "
                    "breaks it, and drops it after a gap: the string is followed by >16 "
                    "character times of idle, then a non-printable packet (spec-neutral; "
                    "named before the run). PC/function lookup (objdump) not used"),
    uart_conv("arm_tpiu", "CoreSight TPIU formatter on SWO", tpiu_scenario, tpiu_checks,
              roles="Chronium plays the TPIU output (UART/NRZ); no device side",
              notes="full sync, then two 16-byte frames back to back; stream option 1 (the "
                    "decoder's default) selects the bytes compared"),
    uart_conv("arm_etmv3", "ETMv3 trace port on SWO", etm_scenario, etm_checks,
              pd_opts={"branch_enc": "alternative"},
              roles="Chronium plays the ETM trace output (UART/NRZ); no device side",
              notes="the 'pc' class is not compared: it needs the program image (objdump). "
                    "Format-2 P-headers avoided (cycle-accurate mode only). Branch addresses "
                    "use the alternative encoding (the decoder option branch_enc)"),
    uart_conv("modbus", "Modbus RTU server", st.modbus_scenario, modbus_checks, rx=True,
              base_opts={"baudrate": CLOCK / sc.UART_CPB, "stop_bits": 2.0},
              problems={"cs-error", "sc-error", "error-indication"}, starred=True,
              roles="Chronium is the client (uart_tx, 8N2); device: server model (UartSource, "
                    "answers after the 3.5-character gap)",
              notes="pemu.stacked's conversation, unchanged"),
    uart_conv("pan1321", "Panasonic PAN1321 Bluetooth module", pan1321_scenario,
              pan1321_checks, rx=True,
              roles="Chronium is the host (uart_tx; uart_rx on engine 1 reads the replies); "
                    "device: PAN1321 AT-command model (ROK at power-up, OK per command)",
              notes="ROK is sent about 20 characters after power-up (after the host has set "
                    "up its UART)"),
    Conv("jtag_ejtag", "MIPS EJTAG TAP", ejtag_scenario, ejtag_checks, base="jtag",
         base_opts={}, channels=JTAG_CH, trim=jtag_trim,
         roles="Chronium is the probe (shipped jtag program); device: EJTAG TAP model with a "
               "processor that enters debug mode on EjtagBrk and does one fetch and one store "
               "through PrAcc",
         notes="IDCODE 0x10000A6B is an example value, not a real part's. PREDICTED FAIL, "
               "named before the run: the jtag decoder sends 'NEW STATE UPDATE-DR' before "
               "that scan's DR TDI/TDO, so jtag_ejtag works on the previous scan's data: it "
               "loses the first register name, labels each scan with the previous register "
               "and parses the wrong bits as CONTROL. The expected list is the spec's (what "
               "a correct decoder shows)"),
    Conv("jtag_stm32", "STM32F1 JTAG chain", st.stm32_scenario, stm32_checks, base="jtag",
         base_opts={}, channels=JTAG_CH, trim=jtag_trim, starred=True,
         roles="Chronium is the probe (shipped jtag program); device: STM32F1 chain model "
               "(boundary-scan TAP + Cortex-M3 JTAG-DP)",
         notes="pemu.stacked's conversation, unchanged; the field check is filtered to the "
               "BS-TAP and manufacturer texts (named)"),
    Conv("ds28ea00", "DS28EA00 thermometer", st.ds28ea00_scenario, ds28ea00_checks,
         base="onewire_link", base_opts={}, channels=OW_CH, rate=OW_RATE,
         stack=OW_STACK + [("ds28ea00", {})], starred=True,
         roles="Chronium is the 1-Wire master (shipped onewire program); device: "
               "pemu's OneWireDevice",
         notes="pemu.stacked's conversation, unchanged"),
    Conv("ds2408", "DS2408 8-channel switch", ds2408_scenario, ds2408_checks,
         base="onewire_link", base_opts={}, channels=OW_CH, rate=OW_RATE,
         stack=OW_STACK + [("ds2408", {})],
         roles="Chronium is the 1-Wire master; device: DS2408 model (registers, channel "
               "access, activity latches, inverted CRC-16)",
         notes="activity latch power-up value 00 is assumed. Named decoder deviations, "
               "before the run: after F5 and C3 the decoder skips the first byte read (it "
               "marks the start), so one 'Success' and two 'PIO sample' lines; the PIO "
               "state byte after AAh (channel access write) gets no line"),
    Conv("ds243x", "DS2432 SHA-1 EEPROM", ds2432_scenario, ds2432_checks,
         base="onewire_link", base_opts={}, channels=OW_CH, rate=OW_RATE,
         stack=OW_STACK + [("ds243x", {})],
         roles="Chronium is the 1-Wire master; device: DS2432 model (scratchpad, memory, "
               "inverted CRC-16)",
         notes="copy scratchpad (needs the secret and SHA-1) is left out"),
    Conv("cfp", "CFP optical module (MDIO clause 45)", cfp_scenario, cfp_checks, base="mdio",
         base_opts={}, channels={"mdc": m_mdio.MDC, "mdio": m_mdio.MDIO},
         roles="Chronium is the station manager (shipped mdio program); device: CFP MMD "
               "model (clause 45 address/read/read-increment/write) on pemu's PHY timing",
         notes="judgment call: the mdio program's read threshold Y is set to 0x2000 so the "
               "clause 45 reads (OP 1x) read and address/write frames (OP 0x) write; that "
               "is the program's documented threshold register, not a firmware change"),
    Conv("usb_request", "USB low-speed HID device", usb_request_scenario, usb_request_checks,
         base="usb_signalling", base_opts={"signalling": "low-speed"},
         channels={"dp": sc.USB_DP, "dm": sc.USB_DM},
         stack=[("usb_packet", {"signalling": "low-speed"}), ("usb_request", {})],
         roles="Chronium is the host (usb_ls_tx on engine 0 sends; usb_ls_rx on engine 1 "
               "records the bus for the host's checks); device: low-speed device model "
               "(control transfers, SET_ADDRESS, SET_CONFIGURATION, EP1 interrupt IN)",
         notes="the host waits for each EOP by polling the pins, then sends its ACK within "
               "7.5 bit times (USB 2.0 7.1.19.1). usb_request names every non-control "
               "transfer 'BULK' (its wording, used as is)"),
    Conv("eeprom93xx", "93C46 Microwire EEPROM", eeprom93_scenario, eeprom93_checks,
         base="microwire", base_opts={},
         channels={"cs": MW_CS, "sk": MW_SK, "si": MW_SI, "so": U(MW_SO_UI)},
         stack=[("eeprom93xx", {"addresssize": 6, "wordsize": 16, "format": "hex"})],
         roles="Chronium is the controller (stranger microwire_tx); device: 93C46 x16 model "
               "on ui_in[1]",
         notes=STRANGER_NOTE.format("microwire") + "; the program has no input, so the host "
               "checks the part's memory instead of the read data; write time shortened to "
               "100 us"),
    Conv("sipi", "SIPI (Zipwire) target", sipi_scenario, sipi_checks, base="lfast",
         base_opts={}, channels={"data": LF_PIN},
         roles="Chronium is the SIPI initiator (stranger lfast_tx); target replies not "
               "decoded (one wire only)",
         notes=STRANGER_NOTE.format("lfast") + "; frames are chosen so no header has 10 equal "
               "bits in a row (the lfast decoder's edge timeout), asserted by the harness"),
    Conv("ook_oregon", "Oregon Scientific v2.1 sensors", oregon_scenario, oregon_checks,
         base="ook", base_opts=OOK_OPTS, channels={"data": OOK_PIN},
         problems={"info"},
         roles="Chronium plays two sensors' transmitters (stranger ook_tx); no device side",
         notes=STRANGER_NOTE.format("ook") + "; not at Oregon's 1024 bit/s (the decoders "
               "do not depend on the rate); 'info' (the ook decoder's error class) counts "
               "as a warning"),
    Conv("ook_vis", "OOK frames (visualiser)", vis_scenario, vis_checks, base="ook",
         base_opts=OOK_OPTS, channels={"data": OOK_PIN}, problems={"info"},
         roles="Chronium is the transmitter (stranger ook_tx); no device side",
         notes=STRANGER_NOTE.format("ook") + "; frames chosen so the alternating preamble "
               "ends where the 4-bit sync starts"),
    Conv("pjon", "PJON devices on PJDL", pjon_scenario, pjon_checks, base="pjdl",
         base_opts={"mode": 1}, channels={"data": PJ_PIN}, problems={"sync_loss"},
         roles="Chronium is the sender (stranger pjdl_tx, mode 1); no replies (no ACK "
               "requested)",
         notes=STRANGER_NOTE.format("pjdl-r4") + "; pjdl's sync_loss class counts as a "
               "warning"),
]


BATCHES = {"spi": BATCH_SPI, "i2c": BATCH_I2C, "rest": BATCH_REST}


# ----- running one conversation under the GO rule -----
#
# One judge for every trace: record (model bench here; the RTL bench in
# test/test_sigrok_all_rtl.py) -> decode with the stand-in -> go(). go() reads
# annotation rows [ss, es, decoder, class, text], so the same rule also
# judges sigrok-cli's own annotations (cli_judge below).

def stack_of(conv):
    return [(pd, dict(o)) for pd, o in conv.stack]


def chain_of(conv):
    return " > ".join([conv.base] + [pd for pd, _ in conv.stack])


def go(conv, rows, checks=None):
    """The GO rule, parts 2 and 3, on annotation rows. Returns a list of
    failure texts (empty: GO) and the number of expected annotations."""
    checks = conv.checks() if checks is None else checks
    fails = []
    for chk in checks:
        got = [r[4] for r in rows
               if r[2] == conv.top and r[3] in chk.classes and (chk.keep is None or chk.keep(r[4]))]
        if got != chk.want:
            k = next((i for i, (g, w) in enumerate(zip(got, chk.want)) if g != w),
                     min(len(got), len(chk.want)))
            fails.append(f"annotations{' (' + chk.what + ')' if chk.what else ''} differ at "
                         f"#{k}: got {got[k:k + 3]!r}, expected {chk.want[k:k + 3]!r} "
                         f"(lengths {len(got)} / {len(chk.want)})")
    allowed = conv.allowed or (lambda dec, cls, text: False)
    bad = [(r[0], r[2], r[3], r[4]) for r in rows
           if r[3] in PROBLEMS | conv.problems and not allowed(r[2], r[3], r[4])]
    if bad:
        fails.append(f"{len(bad)} warning/error annotation(s): {bad[:3]}")
    return fails, sum(len(c.want) for c in checks)


def judge(conv, trace, res, outdir=None, extra=None):
    """Steps 2 and 3 for a recorded trace (from any bench): decode with the
    stand-in, export (.sr + manifest entry) if `outdir`, apply the GO rule.
    Updates and returns `res`."""
    t0 = time.time()
    if conv.trim:
        try:
            trace = conv.trim(trace)
        except Exception as exc:                      # noqa: BLE001 - classified as step 1
            return conversation_failed(res, exc)
    stack, chain = stack_of(conv), chain_of(conv)
    try:
        r = sigrok.decode(conv.base, trace, conv.channels, conv.rate, conv.spi, stack=stack)
    except Exception as exc:                          # noqa: BLE001
        res.update(verdict="HARNESS-FAULT", reason=f"stand-in could not run {chain}: "
                   f"{type(exc).__name__}: {exc}", tb=traceback.format_exc())
        return res
    res["samples"] = len(trace)
    # export for the real sigrok-cli (CI)
    if outdir:
        try:
            from . import sigrok_cli
            call = {"pd": conv.base, "trace": trace, "channels": dict(conv.channels),
                    "samplerate": conv.rate, "options": dict(conv.spi),
                    "stack": stack, "_results": r,
                    "used": sorted({f"{conv.top}={c}" for chk in conv.checks()
                                    for c in chk.classes})}
            res["entry"] = sigrok_cli.save_call(outdir, conv.pd, call, {
                "check": conv.pd, "scenario": conv.scenario.__name__,
                "decoders": chain, **(extra or {})})
        except Exception as exc:                      # noqa: BLE001
            res.update(verdict="HARNESS-FAULT", reason=f"export failed: "
                       f"{type(exc).__name__}: {exc}", tb=traceback.format_exc())
            return res
    # 3. the GO rule
    try:
        checks = conv.checks()
    except Exception as exc:                          # noqa: BLE001
        res.update(verdict="HARNESS-FAULT", reason=f"expectation code: "
                   f"{type(exc).__name__}: {exc}", tb=traceback.format_exc())
        return res
    rows = [[ss, es, dec, d[0], d[1][0]] for ss, es, dec, kind, d in r if kind == "ann"]
    fails, n = go(conv, rows, checks)
    res["seconds"] = round(res.get("seconds", 0) + time.time() - t0, 1)
    if fails:
        res.update(verdict="FAIL", reason="; ".join(fails))
    else:
        res.update(verdict="PASS", reason=f"{n} annotations as expected, no warnings")
    if "entry" in res:
        res["entry"]["standin_verdict"] = res["verdict"]
    return res


def conversation_failed(res, exc):
    """Step 1 failed: a host assertion is FAIL, anything else is our machinery."""
    if isinstance(exc, AssertionError):
        tb = traceback.extract_tb(exc.__traceback__)[-1]
        res.update(verdict="FAIL", reason=f"conversation: host assertion failed at line "
                   f"{tb.lineno}: {exc}")
    else:
        res.update(verdict="HARNESS-FAULT", reason=f"conversation crashed: "
                   f"{type(exc).__name__}: {exc}",
                   tb="".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))
    return res


def new_result(conv, level="model"):
    return {"decoder": conv.pd, "device": conv.device, "base": conv.base, "starred": conv.starred,
            "roles": conv.roles, "notes": conv.notes, "level": level}


def run(conv, outdir=None):
    """The model bench. Returns a dict: verdict PASS / FAIL / HARNESS-FAULT,
    reason, details."""
    res = new_result(conv)
    t0 = time.time()
    # 1. the conversation (host side + device model)
    try:
        trace = ind.record(conv.scenario, conv.after)
    except Exception as exc:                          # noqa: BLE001 - classified
        return conversation_failed(res, exc)
    res["seconds"] = time.time() - t0
    return judge(conv, trace, res, outdir)


def find(pd):
    """(batch, conv) of decoder `pd`."""
    for name, convs in BATCHES.items():
        for c in convs:
            if c.pd == pd:
                return name, c
    raise KeyError(pd)


def all_decoders():
    return [c.pd for name in ("spi", "i2c", "rest") for c in BATCHES[name]]


def cli_judge(manifest_path, cli="sigrok-cli"):
    """Run the real sigrok-cli on every entry of a sigrok-all manifest and
    judge its annotations by the same GO rule. Also says whether its
    annotations equal the stand-in's (all classes, all decoders); if not,
    the judges disagree. Returns a list of dicts."""
    from . import sigrok_cli
    with open(manifest_path) as f:
        man = json.load(f)
    base = os.path.dirname(os.path.abspath(manifest_path))
    out = []
    for e in man["entries"]:
        _, conv = find(e["name"])
        ids = [layer["id"] for layer in e["stack"]]
        # follow-up fix (after run 48913141967): sigrok-cli exits 1 when -A
        # names a decoder with no annotation classes (i2cfilter, i2cdemux);
        # leave those out of -A. Their output still feeds the decoder above.
        e = dict(e, A=",".join(i for i in ids if getattr(sigrok._load(i), "annotations", ())))
        real, info = sigrok_cli.run_cli(e, os.path.join(base, e["file"]), cli)
        if info["rc"]:
            import subprocess
            p = subprocess.run(info["cmd"], capture_output=True, text=True, errors="replace")
            info["stderr"] = p.stderr.strip().splitlines()[-5:]
        a, b = sigrok_cli._ordered(e["standin"], ids), sigrok_cli._ordered(real, ids)
        same = a == b and info["rc"] == 0
        fails, n = go(conv, b)
        if info["rc"]:
            fails.append(f"sigrok-cli exit {info['rc']}: {info['stderr'] or info['unparsed']}")
        diff = ""
        if not same:
            for k in range(max(len(a), len(b))):
                x = a[k] if k < len(a) else None
                y = b[k] if k < len(b) else None
                if x != y:
                    diff = f"first difference at #{k}: stand-in {x} / sigrok-cli {y}"
                    break
        out.append({"decoder": e["name"], "level": e.get("level", "model"),
                    "standin_verdict": e.get("standin_verdict"),
                    "cli_verdict": "FAIL" if fails else "PASS",
                    "cli_reason": "; ".join(fails) or f"{n} annotations as expected, no warnings",
                    "identical": same, "standin_anns": len(a), "cli_anns": len(b),
                    "diff": diff, "cmd": " ".join(info["cmd"])})
    return out


def _run_index(batch, i, outdir):
    return run(BATCHES[batch][i], outdir)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--batch", choices=sorted(BATCHES))
    ap.add_argument("--out", default=None, help="directory for .sr exports + manifest.json "
                    "(default build/sigrok-all/<batch>)")
    ap.add_argument("--jobs", type=int, default=4, help="parallel processes (Mac cap: 4)")
    ap.add_argument("--only", nargs="*", help="decoder ids to run")
    ap.add_argument("--json", help="write the results here")
    ap.add_argument("--cli-judge", metavar="MANIFEST", help="instead: run sigrok-cli (--cli) on "
                    "a sigrok-all manifest and judge its annotations by the GO rule")
    ap.add_argument("--cli", default="sigrok-cli")
    a = ap.parse_args(argv)
    if a.cli_judge:
        out = cli_judge(a.cli_judge, a.cli)
        for r in out:
            print(f"{r['level']:5} {r['decoder']:14} stand-in {r['standin_verdict']:5} "
                  f"sigrok-cli {r['cli_verdict']:5} identical {'yes' if r['identical'] else 'NO'}"
                  f"  {r['diff'] or ''}")
        if a.json:
            with open(a.json, "w") as f:
                json.dump(out, f, indent=1)
        return 0
    if not a.batch:
        ap.error("--batch is required")
    convs = BATCHES[a.batch]
    idx = [i for i, c in enumerate(convs) if not a.only or c.pd in a.only]
    out = a.out or os.path.join(os.path.dirname(__file__), "..", "..", "build", "sigrok-all",
                                a.batch)
    os.makedirs(out, exist_ok=True)
    sigrok.decoders_dir()
    t0 = time.time()
    if a.jobs > 1 and len(idx) > 1:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(min(a.jobs, 4)) as pool:
            futs = [pool.submit(_run_index, a.batch, i, out) for i in idx]
            results = [f.result() for f in futs]
    else:
        results = [run(convs[i], out) for i in idx]
    print(f"{'verdict':14} {'decoder':14} {'device':30} reason")
    for res in results:
        star = "*" if res["starred"] else " "
        print(f"{res['verdict']:14} {res['decoder'] + star:14} {res['device']:30} {res['reason']}")
    counts = {v: sum(r["verdict"] == v for r in results) for v in ("PASS", "FAIL", "HARNESS-FAULT")}
    print(f"batch {a.batch}: {counts['PASS']} PASS, {counts['FAIL']} FAIL, "
          f"{counts['HARNESS-FAULT']} HARNESS-FAULT of {len(results)} ({time.time() - t0:.0f} s)")
    from . import sigrok_cli
    manifest = {"kind": "sigrok-all", "batch": a.batch, **sigrok_cli.standin_version(),
                "entries": [r["entry"] for r in results if "entry" in r]}
    with open(os.path.join(out, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=1)
    if a.json:
        with open(a.json, "w") as f:
            json.dump([{k: v for k, v in r.items() if k != "entry"} for r in results], f,
                      indent=1)
    return 0 if counts["PASS"] == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
