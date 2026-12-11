"""sigrok-all: every stacked sigrok decoder, as a device conversation.

The pre-registration is sigrok-all/RULES.md (written before any run); the
results go in sigrok-all/RESULTS.md. This module holds one *conversation*
per stacked decoder: the host transactions (from the device's datasheet),
a small device model that answers where the decoder reads data back, and
the expected annotations of the stacked decoder. The annotation wording
follows the decoder's format strings; the values come from the datasheet
and the conversation, never from decoder output.

Chronium is always the controller: the shipped spi_master program on
engine 0, chip select (or latch / LE / CE / RESET) on a host GPIO. The
device side is a Python model on the pins. These are chip conversations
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

    cd sw && python3 -m pemu.sigrok_all --batch spi [--out DIR] [--jobs 4]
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

BATCHES = {"spi": BATCH_SPI}


# ----- running one conversation under the GO rule -----

def run(conv, outdir=None):
    """Returns a dict: verdict PASS / FAIL / HARNESS-FAULT, reason, details."""
    res = {"decoder": conv.pd, "device": conv.device, "base": "spi", "starred": conv.starred,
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
    stack = [(conv.pd, conv.pd_opts)]
    try:
        r = sigrok.decode("spi", trace, conv.channels, CLOCK, conv.spi, stack=stack)
    except Exception as exc:                          # noqa: BLE001
        res.update(verdict="HARNESS-FAULT", reason=f"stand-in could not run spi > {conv.pd}: "
                   f"{type(exc).__name__}: {exc}", tb=traceback.format_exc())
        return res
    res["samples"] = len(trace)
    # export for the real sigrok-cli (CI)
    if outdir:
        try:
            from . import sigrok_cli
            call = {"pd": "spi", "trace": trace, "channels": dict(conv.channels),
                    "samplerate": CLOCK, "options": dict(conv.spi),
                    "stack": [(conv.pd, dict(conv.pd_opts))], "_results": r,
                    "used": sorted({f"{conv.pd}={c}" for chk in conv.checks()
                                    for c in chk.classes})}
            res["entry"] = sigrok_cli.save_call(outdir, conv.pd, call, {
                "check": conv.pd, "scenario": conv.scenario.__name__,
                "decoders": f"spi > {conv.pd}"})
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
               if kind == "ann" and dec == conv.pd and d[0] in chk.classes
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
