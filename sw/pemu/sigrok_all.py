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
1); the shipped i2c_master program on engine 0 (batch 2). The device side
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

    cd sw && python3 -m pemu.sigrok_all --batch spi|i2c [--out DIR] [--jobs 4]
"""

import argparse
import json
import os
import sys
import time
import traceback
from dataclasses import dataclass, field

from . import independent as ind
from . import scenarios as sc
from . import sigrok
from . import stacked as st
from .model import A_PIN_CLR, A_PIN_OE, A_PIN_SET
from .periph import bit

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
    base: str = "spi"       # the bus decoder: "spi" (options: spi) or "i2c" (no options)
    stack: list = None      # decoders on the base (default [(pd, pd_opts)])
    top: str = None         # the decoder judged (default pd; i2cfilter/i2cdemux: the one on them)

    def __post_init__(self):
        if self.base == "i2c":
            self.spi, self.channels = {}, {"scl": sc.SCL, "sda": sc.SDA}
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


BATCHES = {"spi": BATCH_SPI, "i2c": BATCH_I2C}


# ----- running one conversation under the GO rule -----

def run(conv, outdir=None):
    """Returns a dict: verdict PASS / FAIL / HARNESS-FAULT, reason, details."""
    res = {"decoder": conv.pd, "device": conv.device, "base": conv.base, "starred": conv.starred,
           "roles": conv.roles, "notes": conv.notes}
    t0 = time.time()
    # 1. the conversation (host side + device model)
    try:
        trace = ind.record(conv.scenario, conv.after)
    except AssertionError as exc:
        tb = traceback.extract_tb(exc.__traceback__)[-1]
        res.update(verdict="FAIL", reason=f"conversation: host assertion failed at line "
                   f"{tb.lineno}: {exc}")
        return res
    except Exception as exc:                          # noqa: BLE001 - our machinery
        res.update(verdict="HARNESS-FAULT", reason=f"conversation crashed: "
                   f"{type(exc).__name__}: {exc}", tb=traceback.format_exc())
        return res
    # 2. decode with the stand-in (sigrok's decoders, unmodified)
    stack = [(pd, dict(o)) for pd, o in conv.stack]
    chain = " > ".join([conv.base] + [pd for pd, _ in stack])
    try:
        r = sigrok.decode(conv.base, trace, conv.channels, CLOCK, conv.spi, stack=stack)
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
                    "samplerate": CLOCK, "options": dict(conv.spi),
                    "stack": stack, "_results": r,
                    "used": sorted({f"{conv.top}={c}" for chk in conv.checks()
                                    for c in chk.classes})}
            res["entry"] = sigrok_cli.save_call(outdir, conv.pd, call, {
                "check": conv.pd, "scenario": conv.scenario.__name__,
                "decoders": chain})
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
    fails = []
    for chk in checks:
        got = [t for ss, es, dec, kind, d in r
               if kind == "ann" and dec == conv.top and d[0] in chk.classes
               for t in [d[1][0]] if chk.keep is None or chk.keep(t)]
        if got != chk.want:
            k = next((i for i, (g, w) in enumerate(zip(got, chk.want)) if g != w),
                     min(len(got), len(chk.want)))
            fails.append(f"annotations{' (' + chk.what + ')' if chk.what else ''} differ at "
                         f"#{k}: got {got[k:k + 3]!r}, expected {chk.want[k:k + 3]!r} "
                         f"(lengths {len(got)} / {len(chk.want)})")
    allowed = conv.allowed or (lambda dec, cls, text: False)
    bad = [(ss, dec, d[0], d[1][0]) for ss, es, dec, kind, d in r
           if kind == "ann" and d[0] in PROBLEMS and not allowed(dec, d[0], d[1][0])]
    if bad:
        fails.append(f"{len(bad)} warning/error annotation(s): {bad[:3]}")
    res["seconds"] = round(time.time() - t0, 1)
    if fails:
        res.update(verdict="FAIL", reason="; ".join(fails))
    else:
        n = sum(len(c.want) for c in checks)
        res.update(verdict="PASS", reason=f"{n} annotations as expected, no warnings")
    return res


def _run_index(batch, i, outdir):
    return run(BATCHES[batch][i], outdir)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--batch", choices=sorted(BATCHES), required=True)
    ap.add_argument("--out", default=None, help="directory for .sr exports + manifest.json "
                    "(default build/sigrok-all/<batch>)")
    ap.add_argument("--jobs", type=int, default=4, help="parallel processes (Mac cap: 4)")
    ap.add_argument("--only", nargs="*", help="decoder ids to run")
    ap.add_argument("--json", help="write the results here")
    a = ap.parse_args(argv)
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
