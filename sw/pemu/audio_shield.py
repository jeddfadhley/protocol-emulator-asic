"""Chronium drives off-the-shelf audio parts: an I2S amplifier and a codec.

    python3 -m pemu.audio_shield sim                  # all checks on the Python model
    python3 -m pemu.audio_shield board amp            # tone into the MAX98357A amp
    python3 -m pemu.audio_shield board shield         # codec: CHIP_ID, init, tone on LINE OUT
    python3 -m pemu.audio_shield board capture        # codec: line in -> Chronium (stretch)

Parts (bench plan: private/drafts/plan-audio-shield.md):

* Adafruit MAX98357A breakout (product 3006): I2S in, class-D speaker out.
  Needs BCLK, LRCLK and DIN only; it makes its own clocks from BCLK
  (no MCLK). LRCLK range 3 is 30.4-50.4 kHz and BCLK must be 32, 48 or
  64 x LRCLK (MAX98357A/B datasheet, Digital audio interface table), so
  i2s.pasm's 48.828 kHz with 32 bit clocks a frame is in range.
* PJRC Teensy Audio Adaptor Rev D: an NXP SGTL5000 codec. I2C control at
  address 0x0A (20-QFN part: always 0001010, datasheet "I2C"), 16-bit
  register addresses and 16-bit data, MSB first. In I2S slave mode the
  SGTL5000 needs SYS_MCLK synchronous to the frame clock (256, 384 or 512
  Fs; datasheet "Clocking" and CHIP_I2S_CTRL: the PLL needs master mode).
  Chronium makes MCLK itself (sw/programs/mclk.pasm, 12.5 MHz = 256 x
  48.828 kHz, from the same 50 MHz clock as BCLK).

Engines: 0 = I2S out (i2s.pasm, DMA0 ring over packet RAM 0-127),
1 = MCLK (mclk.pasm), 2 = I2C (i2c_master.pasm), reloaded after the
codec's set-up as the I2S receiver (i2s_rx.pasm, DMA2 into RAM 256+).

Init values: PJRC's control_sgtl5000.cpp (AudioControlSGTL5000::enable,
slave branch; MIT-style licence, Copyright (c) 2014 Paul Stoffregen, the
notice requires keeping the copyright and funding notice with copies of
the software; we copy register values, not code), changed for our
clocks: CHIP_CLK_CTRL 0x0008 (48 kHz, 256 Fs) and CHIP_I2S_CTRL 0x0130
(slave, SCLKFREQ = 32 Fs, 16 bits, I2S). Each value is checked against the
SGTL5000 datasheet (Rev. 7) register tables.
"""

import argparse
import asyncio
import math
import sys
import time

from .host import EngineConfig, ctrl, ctrl2, setup_writes
from .model import A_CTRL, A_CTRL2, A_PIN_OE
from .more import program
from .more.i2s import Dac
from .periph import bit

CLK_HZ = 50_000_000

# ----- pins (Chronium pin numbers; Basys 3 Pmod in brackets) -----
SDA, SCL = 0, 1          # uio[0], uio[1]  (JA1, JA2): open drain, I2C
BCLK, WS, DIN = 2, 3, 4  # uio[2..4]       (JA3, JA4, JA7): I2S out, readable back
MCLK = 11                # uo_out[3]       (JB4)
DOUT = 10                # ui_in[2]        (JC2): I2S data from the codec
OE_MASK = (1 << BCLK) | (1 << WS) | (1 << DIN)

E_I2S, E_MCLK, E_CTL = 0, 1, 2
I2S_CLKDIV = 15                    # 2 ticks x 16 clocks a bit: 1,024 clocks a frame
FRAME_CLOCKS = 32 * 2 * (I2S_CLKDIV + 1)
FS = CLK_HZ / FRAME_CLOCKS         # 48,828.125 Hz
MCLK_CLKDIV = 1                    # 4 clocks a period: 12.5 MHz
MCLK_PERIOD = 2 * (MCLK_CLKDIV + 1)
TONE_WORDS = 128                   # the legacy DMA window: 64 frames a loop
RX_ADDR, RX_WORDS = 256, 512       # capture buffer in packet RAM

# ----- the SGTL5000 -----
I2C_ADDR = 0x0A
CHIP_ID, CHIP_DIG_POWER, CHIP_CLK_CTRL, CHIP_I2S_CTRL = 0x0000, 0x0002, 0x0004, 0x0006
CHIP_SSS_CTRL, CHIP_ADCDAC_CTRL, CHIP_DAC_VOL = 0x000A, 0x000E, 0x0010
CHIP_ANA_ADC_CTRL, CHIP_ANA_HP_CTRL, CHIP_ANA_CTRL = 0x0020, 0x0022, 0x0024
CHIP_LINREG_CTRL, CHIP_REF_CTRL, CHIP_MIC_CTRL = 0x0026, 0x0028, 0x002A
CHIP_LINE_OUT_CTRL, CHIP_LINE_OUT_VOL, CHIP_ANA_POWER = 0x002C, 0x002E, 0x0030
CHIP_SHORT_CTRL = 0x003C

# (register, value, why). PJRC enable() slave branch unless noted.
INIT = [
    (CHIP_ANA_POWER, 0x4060, "VDDD from the board's 1.8 V regulator"),
    (CHIP_LINREG_CTRL, 0x006C, "VDDA and VDDIO above 3.1 V: charge pump from VDDIO"),
    (CHIP_REF_CTRL, 0x01F2, "VAG 1.575 V, bias +12.5 %"),
    (CHIP_LINE_OUT_CTRL, 0x0F22, "LINE OUT reference 1.65 V, 0.54 mA"),
    (CHIP_SHORT_CTRL, 0x4446, "headphone short trip 125 mA"),
    (CHIP_ANA_CTRL, 0x0137, "everything muted, zero-cross detectors on"),
    (CHIP_ANA_POWER, 0x40FF, "power up LINE OUT, HP, ADC, DAC"),
    (CHIP_DIG_POWER, 0x0073, "I2S in/out, DAP, DAC, ADC"),
    None,                                    # PJRC waits 400 ms here
    (CHIP_LINE_OUT_VOL, 0x1D1D, "LINE OUT about 1.3 V peak to peak (PJRC)"),
    (CHIP_CLK_CTRL, 0x0008, "ours: SYS_FS 48 kHz, MCLK_FREQ 256 Fs, no PLL"),
    (CHIP_I2S_CTRL, 0x0130, "ours: slave, SCLKFREQ 32 Fs, DLEN 16 bits, I2S"),
    (CHIP_SSS_CTRL, 0x0010, "ADC -> I2S out, I2S in -> DAC"),
    (CHIP_ADCDAC_CTRL, 0x0000, "DAC unmuted"),
    (CHIP_DAC_VOL, 0x3C3C, "DAC 0 dB"),
    (CHIP_ANA_HP_CTRL, 0x7F7F, "headphones at the lowest level"),
    (CHIP_ANA_ADC_CTRL, 0x0055, "line-in gain +7.5 dB (PJRC inputSelect(LINEIN))"),
    (CHIP_ANA_CTRL, 0x0026, "LINE OUT and HP unmuted, ADC input = LINE IN, ZCD on"),
]
MIC_INIT = [(CHIP_MIC_CTRL, 0x0173, "mic bias, +40 dB preamp (PJRC)"),
            (CHIP_ANA_ADC_CTRL, 0x0088, "+12 dB"),
            (CHIP_ANA_CTRL, 0x0022, "ADC input = MIC")]


class Sgtl5000:
    """A behavioural SGTL5000 on the wires, written from the datasheet:
    I2C target (address 0x0A, 16-bit address and data), a register file,
    an I2S slave that checks its clocks against CHIP_CLK_CTRL and
    CHIP_I2S_CTRL, and DOUT (line in -> ADC -> I2S out) as a ui device.

    It plays the DAC samples it receives only when the set-up is right:
    MCLK edges per frame = 256/384/512 as MCLK_FREQ says, 32 or 64 bit
    clocks a frame as SCLKFREQ says, slave mode, DAC and I2S_IN powered,
    and the DAC routed from I2S in. `problems()` lists what is wrong."""

    REVID = 0x11                              # unknown on the real board: any 0xA0xx is good

    def __init__(self, sda=SDA, scl=SCL, mclk=MCLK, bclk=BCLK, ws=WS, din=DIN,
                 line_in=None):
        self.pins = (sda, scl, mclk, bclk, ws, din)
        self.regs = {CHIP_ID: 0xA000 | self.REVID, CHIP_DIG_POWER: 0, CHIP_CLK_CTRL: 0x0008,
                     CHIP_I2S_CTRL: 0x0010, CHIP_SSS_CTRL: 0x0010, CHIP_ADCDAC_CTRL: 0x020C,
                     CHIP_ANA_CTRL: 0x0111, CHIP_ANA_POWER: 0x7060}
        self.writes = []                      # (reg, value) in order
        self.prev = None
        self.state, self.nbit, self.shift, self.bytes = "idle", 0, 0, []
        self.drive_sda = 0
        self.ptr, self.out_word, self.rd = 0, 0, 0
        self.mclk_count, self.bclk_count, self.ratios, self.mclk_total = 0, 0, [], 0
        self.dac = Dac(bclk, ws, din)          # what reaches the DAC
        self.line_in = line_in or (lambda n: (0, 0))
        self.frame = 0
        self.dout_word, self.dout_n, self.dout = 0, 0, 0
        self.ws_prev = 1

    # --- I2C ---
    def step(self, wires):
        sda_p, scl_p, mclk_p, bclk_p, ws_p, _ = self.pins
        sda, scl = bit(wires, sda_p), bit(wires, scl_p)
        now = (sda, scl, bit(wires, mclk_p), bit(wires, bclk_p), bit(wires, ws_p))
        if self.prev is not None:
            psda, pscl, pmclk, pbclk, pws = self.prev
            if scl and pscl and psda and not sda:          # START or repeated START
                if self.state == "write" and len(self.bytes) >= 2:
                    self.ptr = self.bytes[0] << 8 | self.bytes[1]
                self.state, self.nbit, self.shift, self.bytes = "addr", 0, 0, []
                self.drive_sda = 0
            elif scl and pscl and not psda and sda:
                self._stop()
            elif scl and not pscl:
                self._i2c_rise(sda)
            elif not scl and pscl:
                self._i2c_fall()
            if now[2] and not pmclk:
                self.mclk_count += 1
                self.mclk_total += 1
            if now[3] and not pbclk:
                self.bclk_count += 1
            if now[3] != pbclk and not now[3]:
                self._bclk_fall(now[4])
        self.prev = now
        if self._audio_on():
            self.dac.step(wires)
        return self.drive_sda << sda_p

    def _i2c_rise(self, sda):
        if self.state in ("addr", "write", "read"):
            if self.nbit < 8:
                self.shift = (self.shift << 1) | sda
            self.nbit += 1
            if self.nbit == 9 and self.state == "read":
                self.state = "read" if sda == 0 else "done"

    def _i2c_fall(self):
        if self.state not in ("addr", "write", "read"):
            self.drive_sda = 0
            return
        if self.nbit == 8:
            if self.state == "addr":
                b = self.shift & 0xFF
                self.ack = (b >> 1) == I2C_ADDR and self.mclk_total >= 8   # reset needs 8 MCLKs
                self.rw = b & 1
            elif self.state == "write":
                self.ack = True
                self.bytes.append(self.shift & 0xFF)
            else:
                self.ack = False
            self.drive_sda = int(self.state != "read" and self.ack)
        elif self.nbit == 9:
            if self.state == "addr":
                self.state = "done" if not self.ack else ("read" if self.rw else "write")
                if self.state == "read":
                    self.out_word = self.regs.get(self.ptr, 0)
                    self.rd = 0
            elif self.state == "read":
                self.rd += 1
            if self.state == "done":
                self.drive_sda = 0
                return
            self.nbit, self.shift = 0, 0
            self._read_bit()
        else:
            self._read_bit()

    def _read_bit(self):
        if self.state == "read" and self.nbit < 8:
            byte = (self.out_word >> (8 if self.rd % 2 == 0 else 0)) & 0xFF
            self.drive_sda = 1 - ((byte >> (7 - self.nbit)) & 1)
        else:
            self.drive_sda = 0

    def _stop(self):
        b = self.bytes
        if self.state == "write" or (self.state == "done" and b):
            if len(b) >= 2:
                self.ptr = b[0] << 8 | b[1]
            if len(b) == 4:
                if self.ptr != CHIP_ID:
                    self.regs[self.ptr] = b[2] << 8 | b[3]
                self.writes.append((self.ptr, b[2] << 8 | b[3]))
        self.state, self.drive_sda, self.bytes = "idle", 0, []

    # --- I2S ---
    def _audio_on(self):
        r = self.regs
        return (r.get(CHIP_DIG_POWER, 0) & 0x21) == 0x21 and not r.get(CHIP_I2S_CTRL, 0) & 0x80 \
            and (r.get(CHIP_SSS_CTRL, 0) >> 4) & 3 == 1

    def _bclk_fall(self, ws):
        # frame boundary: WS falls together with a falling BCLK edge
        if self.ws_prev and not ws:
            if self.frame:
                self.ratios.append((self.mclk_count, self.bclk_count))
            self.mclk_count = self.bclk_count = 0
            self.frame += 1
        self.ws_prev = ws
        self._shift_dout(ws)

    _dout_ws = 1

    def _shift_dout(self, ws):
        if ws != self._dout_ws:            # this bit is the LSB of the old word
            bitv = self.dout_word & 1
            left, right = self.line_in(self.frame)
            self.dout_word = (right if ws else left) & 0xFFFF
            self.dout_n = 16
            self._dout_ws = ws
            self.dout = bitv if self._adc_on() else 0
            return
        if self.dout_n > 1:
            self.dout_n -= 1
            self.dout = (self.dout_word >> self.dout_n) & 1 if self._adc_on() else 0

    def _adc_on(self):
        r = self.regs
        return (r.get(CHIP_DIG_POWER, 0) & 0x42) == 0x42 and (r.get(CHIP_SSS_CTRL, 0) & 3) == 0

    def problems(self):
        """What would stop the real chip from playing, as far as the
        datasheet says (empty list = fine)."""
        out = []
        r = self.regs
        clk, i2s = r.get(CHIP_CLK_CTRL, 0), r.get(CHIP_I2S_CTRL, 0)
        if (clk & 3) == 3:
            out.append("MCLK_FREQ = PLL: the PLL needs I2S master mode")
        want_mclk = (256, 384, 512)[clk & 3] if (clk & 3) < 3 else None
        rate_div = (1, 2, 4, 6)[(clk >> 4) & 3]
        want_bclk = 32 if i2s & 0x100 else 64
        seen = set(self.ratios[2:])
        if not seen:
            out.append("no I2S frames seen")
        for m, b in seen:
            if want_mclk and m != want_mclk * rate_div:
                out.append(f"MCLK edges a frame {m}, CHIP_CLK_CTRL says {want_mclk * rate_div}")
            if b != want_bclk:
                out.append(f"BCLK edges a frame {b}, SCLKFREQ says {want_bclk}")
        if i2s & 0x80:
            out.append("I2S master mode: Chronium drives the clocks")
        if (i2s >> 4) & 3 != 3:
            out.append("DLEN is not 16 bits")
        if (i2s >> 2) & 3 or i2s & 3:
            out.append("not plain I2S format")
        if (r.get(CHIP_ANA_POWER, 0) & 0x0009) != 0x0009:
            out.append("DAC or LINE OUT not powered")
        if r.get(CHIP_ANA_CTRL, 0) & 0x100:
            out.append("LINE OUT muted")
        if r.get(CHIP_ADCDAC_CTRL, 0) & 0x0C:
            out.append("DAC muted")
        return out


class DoutDriver:
    """The codec's DOUT pin as a ui_in device."""

    def __init__(self, codec):
        self.codec = codec

    def step(self, wires):
        return self.codec.dout


# ----- host side (the same code runs on the model and the board) -----

def i2c_word(data=0xFF, start=False, stop=False, ack=False):
    return int(start) << 15 | (~data & 0xFF) << 7 | int(ack) << 6 | int(stop) << 5


def i2c_write_words(reg, value):
    a = I2C_ADDR << 1
    return [i2c_word(a, start=True), i2c_word(reg >> 8), i2c_word(reg & 0xFF),
            i2c_word(value >> 8), i2c_word(value & 0xFF, stop=True)]


def i2c_read_words(reg):
    a = I2C_ADDR << 1
    return [i2c_word(a, start=True), i2c_word(reg >> 8), i2c_word(reg & 0xFF),
            i2c_word(a | 1, start=True), i2c_word(ack=True), i2c_word(ack=False, stop=True)]


def i2c_config(clkdiv):
    return EngineConfig(clkdiv=clkdiv, out_base=SDA, set_base=SDA, set_count=1,
                        side_base=SCL, in_base=SDA, timeout=400)


def i2s_config(clkdiv=I2S_CLKDIV):
    return EngineConfig(clkdiv=clkdiv, out_base=DIN, set_base=DIN, set_count=1, side_base=BCLK,
                        autopull=True, pull_thresh=16)


def mclk_config():
    return EngineConfig(clkdiv=MCLK_CLKDIV, side_base=MCLK)


def rx_config():
    return EngineConfig(clkdiv=0, in_base=DOUT, autopush=True, push_thresh=16)


def tone_words(cycles_l=1, cycles_r=2, amp=8000, frames=TONE_WORDS // 2):
    """One loop of the ring: left `cycles_l` sine periods, right `cycles_r`,
    over `frames` frames (64 frames: 762.9 Hz and 1,525.9 Hz at 48.828 kHz)."""
    out = []
    for n in range(frames):
        out.append(int(round(amp * math.sin(2 * math.pi * cycles_l * n / frames))) & 0xFFFF)
        out.append(int(round(amp * math.sin(2 * math.pi * cycles_r * n / frames))) & 0xFFFF)
    return out


class Run:
    """Engine bookkeeping: which engines run, so a start never stops another."""

    def __init__(self, b):
        self.b, self.on = b, 0

    async def start(self, mask):
        self.on |= mask
        await self.b.write(A_CTRL, ctrl(enable=self.on, restart=mask))
        if self.on >> 2:
            await self.b.write(A_CTRL2, ctrl2(enable=self.on))

    async def stop(self, mask):
        self.on &= ~mask
        await self.b.write(A_CTRL, ctrl(enable=self.on))
        await self.b.write(A_CTRL2, ctrl2(enable=self.on))


async def amp_start(b, run, words=None):
    """I2S out only (the MAX98357A): tone ring in RAM 0-127, forever, no host."""
    await b.write(A_PIN_OE, OE_MASK)
    await b.setup(E_I2S, program("i2s"), 0, i2s_config())
    await b.ram_write(0, words or tone_words())
    await b.dma(E_I2S, 0, 255)
    await run.start(1 << E_I2S)


async def codec_rw(b, words, n):
    await b.send(E_CTL, words)
    return await b.drain(E_CTL, n)


async def codec_read(b, reg):
    res = await codec_rw(b, i2c_read_words(reg), 6)
    acks = [r & 1 for r in res]
    if acks[:4] != [0, 0, 0, 0]:
        raise IOError(f"SGTL5000 did not ACK (acks {acks}): check SDA/SCL, 3.3 V, MCLK")
    return (res[4] >> 1) << 8 | (res[5] >> 1)


async def codec_write(b, reg, value):
    res = await codec_rw(b, i2c_write_words(reg, value), 5)
    if any(r & 1 for r in res):
        raise IOError(f"SGTL5000 NAK writing {reg:#06x}")


async def shield_start(b, run, i2c_clkdiv, wait_s=lambda s: None, mic=False, log=print):
    """MCLK first (the codec's reset needs it), then I2C: CHIP_ID, the init,
    read-back; then the tone on I2S. -> CHIP_ID."""
    await b.write(A_PIN_OE, OE_MASK)                  # SDA/SCL stay inputs: i2c_master drives pindirs
    await b.setup(E_MCLK, program("mclk"), 0, mclk_config())
    await run.start(1 << E_MCLK)
    await b.run(64)
    await b.setup(E_CTL, program("i2c_master"), 0, i2c_config(i2c_clkdiv))
    await run.start(1 << E_CTL)
    chip_id = await codec_read(b, CHIP_ID)
    log(f"CHIP_ID = {chip_id:#06x} ({'GO: SGTL5000' if chip_id >> 8 == 0xA0 else 'NO-GO'})")
    if chip_id >> 8 != 0xA0:
        return chip_id
    steps = list(INIT)
    if mic:                                           # ADC from the mic pads instead of LINE IN
        steps = [s for s in steps[:-1] if s is None or s[0] != CHIP_ANA_ADC_CTRL] + MIC_INIT
    for s in steps:
        if s is None:
            wait_s(0.4)
            continue
        await codec_write(b, s[0], s[1])
    bad = []
    for reg in (CHIP_CLK_CTRL, CHIP_I2S_CTRL, CHIP_SSS_CTRL, CHIP_ANA_POWER, CHIP_DIG_POWER):
        want = [v for r, v, _ in [s for s in steps if s] if r == reg][-1]
        got = await codec_read(b, reg)
        if got != want:
            bad.append(f"{reg:#06x}: wrote {want:#06x}, read {got:#06x}")
    log("register read-back: " + ("all equal" if not bad else "; ".join(bad)))
    if bad:
        raise IOError("register read-back differs: " + "; ".join(bad))
    await amp_start(b, run)
    return chip_id


async def capture_start(b, run):
    """Engine 2 becomes the I2S receiver: RX DMA (channel 2) one-shot into
    RAM_ADDR.., RX_WORDS words."""
    await run.stop(1 << E_CTL)
    await b.setup(E_CTL, program("i2s_rx"), 0, rx_config())
    await b.dma(E_CTL, RX_ADDR, RX_WORDS, rx=True)
    await run.start(1 << E_CTL)


def s16(w):
    return w - 0x10000 if w & 0x8000 else w


def tone_freq(samples, fs=FS):
    """Frequency of the strongest tone by zero crossings with interpolation."""
    xs = [s - sum(samples) / len(samples) for s in samples]
    ups = [i + xs[i] / (xs[i] - xs[i + 1]) for i in range(len(xs) - 1) if xs[i] < 0 <= xs[i + 1]]
    if len(ups) < 2:
        return 0.0
    return fs * (len(ups) - 1) / (ups[-1] - ups[0])


# ----- sim -----

async def sim_amp(b):
    dac = b.monitor(Dac(BCLK, WS, DIN))
    run = Run(b)
    words = tone_words()
    await amp_start(b, run, words)
    await b.run(140 * FRAME_CLOCKS)
    got = dac.frames()
    want = [(words[k], words[k + 1]) for k in range(0, len(words), 2)] * 3
    assert got == want[:len(got)] and len(got) >= 128, "amp: samples differ from the ring"
    dac.check_timing(2 * (I2S_CLKDIV + 1))
    return {"frames": len(got), "fs_hz": FS,
            "left_hz": tone_freq([s16(l) for l, _ in got]), "right_hz": tone_freq([s16(r) for _, r in got])}


async def sim_shield(b, capture=True):
    """The whole shield flow against Sgtl5000: CHIP_ID, init, tone, capture."""
    line_in = lambda n: (int(9000 * math.sin(2 * math.pi * 1000 * n / FS)) & 0xFFFF,
                         int(-5000 * math.sin(2 * math.pi * 2500 * n / FS)) & 0xFFFF)
    codec = b.gpio(Sgtl5000(line_in=line_in))
    b.ui(DoutDriver(codec), DOUT - 8)
    run = Run(b)
    lines = []
    chip_id = await shield_start(b, run, i2c_clkdiv=1, log=lines.append)
    assert chip_id >> 8 == 0xA0, hex(chip_id)
    await b.run(40 * FRAME_CLOCKS)
    probs = codec.problems()
    assert not probs, probs
    got = codec.dac.frames()
    words = tone_words()
    want = [(words[k], words[k + 1]) for k in range(0, len(words), 2)] * 3
    k = want.index(got[0])
    assert got == want[k:k + len(got)] and len(got) >= 30, "codec: DAC samples differ from the ring"
    res = {"chip_id": chip_id, "log": lines, "dac_frames": len(got),
           "mclk_per_frame": sorted(set(m for m, _ in codec.ratios[2:]))}
    if capture:
        await capture_start(b, run)
        await b.run((RX_WORDS // 2 + 8) * FRAME_CLOCKS)
        rx = await b.ram_read(RX_ADDR, RX_WORDS)
        left = [s16(w) for w in rx[0::2]]
        right = [s16(w) for w in rx[1::2]]
        res["rx_left_hz"], res["rx_right_hz"] = tone_freq(left), tone_freq(right)
        res["rx_left_peak"], res["rx_right_peak"] = max(map(abs, left)), max(map(abs, right))
        assert abs(res["rx_left_hz"] - 1000) < 5 and abs(res["rx_right_hz"] - 2500) < 10, res
        assert 8500 < res["rx_left_peak"] <= 9000 and 4500 < res["rx_right_peak"] <= 5000, res
    return res


# ----- MIDI synth: the Mac reads the keys and loads programs; Chronium makes every sample -----

class Synth:
    """Plays MIDI notes on engine 0 with the i2s_synth programs. Mono with
    last-note priority; `arp` plays the last 3 held notes as a fast
    arpeggio. Every instrument switch reloads engine 0 (`select`)."""

    def __init__(self, b, run, kind="square"):
        from . import i2s_synth as S
        self.S, self.b, self.run = S, b, run
        self.kind, self.held, self.vel = None, [], 100
        self.writes = 0
        self.first = kind

    def amp(self):
        return max(1000, self.S.AMP * self.vel // 127)

    async def w(self, addr, value):
        self.writes += 1
        await self.b.write(addr, value)

    async def select(self, kind):
        """Hot reload: stop engine 0, load the instrument, start it. -> host writes used."""
        from .host import load_writes, config_writes
        from .model import A_DMA0_ADDR, A_DMA0_COUNT
        S = self.S
        n0 = self.writes
        await self.run.stop(1 << E_I2S)
        await self.w(A_DMA0_COUNT, 0)                       # no DMA unless arp
        await self.w(A_CTRL, ctrl(enable=self.run.on, flush=1 << E_I2S))   # drop old FIFO words
        for a, v in load_writes(E_I2S, S.program(kind), 0) + config_writes(
                E_I2S, S.program(kind), 0, S.config(kind, self.amp() if self.held else 0)):
            await self.w(a, v)
        if kind == "arp":
            await self.b.ram_write(0, S.ring_for(self.held[-3:]))
            await self.w(A_DMA0_ADDR, 0)
            await self.w(A_DMA0_COUNT, 0x7FF)
        self.kind = kind
        self.on = self.run.on | 1 << E_I2S
        await self.w(A_CTRL, ctrl(enable=self.on, restart=1 << E_I2S))
        self.run.on = self.on
        await self._apply(new=False)
        return self.writes - n0

    async def start(self):
        await self.b.write(A_PIN_OE, OE_MASK)
        return await self.select(self.first)

    async def note_on(self, note, vel=100):
        if note in self.held:
            self.held.remove(note)
        self.held.append(note)
        self.vel = vel
        await self._apply(new=True)

    async def note_off(self, note):
        if note in self.held:
            self.held.remove(note)
            if self.kind != "drum":
                await self._apply(new=False)

    async def _apply(self, new):
        from .model import engine_base, R_CRC, R_Y
        S, base = self.S, engine_base(E_I2S)
        if self.kind == "drum":
            if new and self.held:
                await self.b.push(E_I2S, 1200 + 30 * self.vel)      # frames: 25-100 ms
            return
        if self.kind == "arp":
            await self.b.ram_write(0, S.ring_for(self.held[-3:]))
            await self.w(base + R_CRC, self.amp() if self.held else 0)
            return
        if self.held:
            await self.b.push(E_I2S, S.increment(S.note_hz(self.held[-1])))
            if self.kind != "triangle":
                await self.w(base + R_CRC, self.amp())
        elif self.kind == "triangle":                     # park the phase where the wave is 0
            await self.b.push(E_I2S, 0)
            await self.b.run(3 * FRAME_CLOCKS)
            for _ in range(5):
                await self.w(base + R_Y, 0x4000)
                if await self.b.read(base + R_Y, pop=False) == 0x4000:
                    break
        else:
            await self.w(base + R_CRC, 0)


# Keys that switch instrument (top of a 61-key keyboard; pads usually send these too).
SWITCH_KEYS = {96: "square", 95: "pulse", 94: "triangle", 93: "drum", 92: "arp"}


async def midi_events(b, synth, events, log=lambda s: None, clock=None):
    """Feed (kind, note, velocity) events ('on'/'off'/'pc'). Program
    change 0-4 or a SWITCH_KEYS note switches instrument."""
    from . import i2s_synth as S
    for kind, note, vel in events:
        if kind == "pc" or (kind == "on" and note in SWITCH_KEYS):
            name = S.KINDS[note % 5] if kind == "pc" else SWITCH_KEYS[note]
            t0 = clock() if clock else None
            n = await synth.select(name)
            dt = (clock() - t0) if clock else None
            log(f"instrument {name}: {n} host writes" + (f", {dt * 1e3:.1f} ms" if dt else ""))
        elif kind == "on" and vel:
            await synth.note_on(note, vel)
        elif kind in ("on", "off"):
            await synth.note_off(note)


async def sim_midi(b, out=None):
    """A fake keyboard: each instrument, a note, check the I2S output's
    pitch (and the exact samples for the periodic waves); measure the key
    -> first sample latency and the swap gap on the pins."""
    from . import i2s_synth as S
    dac = b.monitor(Dac(BCLK, WS, DIN))
    run = Run(b)
    syn = Synth(b, run, "square")
    await syn.start()
    await b.run(8 * FRAME_CLOCKS)
    res = {}
    # latency: silence -> key; first non-silent sample after the push
    n0, t0 = len(dac.words), b.cycles
    await syn.note_on(69, 127)
    await b.run(6 * FRAME_CLOCKS)
    loud = [t for _, v, t in dac.words[n0:] if v not in (0, 0xFFFF)]
    res["key_to_sample_us_chip"] = (loud[0] - t0) / 50
    for kind, note in (("square", 69), ("pulse", 72), ("triangle", 60), ("arp", 64), ("drum", 40)):
        sw_t, nw = b.cycles, len(dac.words)
        writes = await syn.select(kind)
        if kind == "arp":
            await syn.note_on(64, 127)
            await syn.note_on(67, 127)
            await syn.note_on(71, 127)
        else:
            await syn.note_on(note, 1 if kind == "drum" else 127)   # drum: 1,230 frames, 25 ms
        start = len(dac.words)
        await b.run({"drum": 1300, "arp": 1100}.get(kind, 300) * FRAME_CLOCKS)
        gap = [t for _, _, t in dac.words[nw:]]
        lefts = [v for c, v, _ in dac.words[start:] if c == "L"]
        f = S.tone_freq(lefts)
        r = {"writes": writes, "board_est_ms": round(writes * 6 * 10e-3, 2),
             "pins_gap_us_sim": None}
        if len(gap) > 1:
            d = [b2 - a for a, b2 in zip(gap, gap[1:])]
            r["pins_gap_us_sim"] = round(max(d) / 50, 1)
        if kind == "arp":
            r["rms"] = round(S.rms(lefts))
            per = [S.tone_freq(lefts[i:i + 250]) for i in range(0, len(lefts) - 250, 50)]
            want = [S.note_hz(n) for n in (64, 67, 71)]
            r["notes_heard_hz"] = [round(min(per, key=lambda f: abs(f - w)), 1) for w in want]
            assert all(abs(h - w) < 0.02 * w for h, w in zip(r["notes_heard_hz"], want)), r
        elif kind == "drum":
            r["burst_frames"] = max(i for i, v in enumerate(lefts) if v) + 1
            r["rms_first_20ms"] = round(S.rms(lefts[:900]))
            r["rms_after_burst"] = round(S.rms(lefts[-50:]))
        else:
            want = S.note_hz(note)
            r["hz"], r["want_hz"] = round(f, 2), round(want, 2)
            assert abs(f - want) < 0.01 * want, (kind, f, want)
            seq = lefts[20:260]                    # well after the switch
            amp = S.AMP if kind != "triangle" else 0
            y0 = S.find_phase(kind, want, amp, seq)
            r["exact_samples"] = y0 is not None
            assert y0 is not None, f"{kind}: samples are not the ideal wave at any phase"
            assert len(set(lefts[50:])) >= 2
        res[kind] = r
        await syn.note_off(note)
        for n in (64, 67, 71):
            await syn.note_off(n)
    assert res["drum"]["rms_first_20ms"] > 5000 and res["drum"]["rms_after_burst"] == 0, res["drum"]
    assert abs(res["drum"]["burst_frames"] - 1230) <= 2, res["drum"]
    assert res["arp"]["rms"] > 5000
    return res


def cmd_sim(args, out):
    from .bench import ModelBench
    ok = True
    runs = [("amp", sim_amp), ("shield", sim_shield)]
    if args.midi:
        runs = [("midi", sim_midi)]
    for name, coro in runs:
        b = ModelBench()
        t = time.time()
        try:
            r = asyncio.run(coro(b))
            print(f"GO   {name}: {r}  ({b.cycles} clocks, {time.time() - t:.1f} s)", file=out)
        except AssertionError as e:
            ok = False
            print(f"NO-GO {name}: {e}", file=out)
    return 0 if ok else 1


# ----- board -----

def board_bench(port):
    from . import fpga
    link = fpga.SerialLink(port)
    link.reset()
    chip = fpga.pemu_board.Pemu(link)
    chip.check()
    hz = link.clock_hz()
    if hz and abs(hz - CLK_HZ) > CLK_HZ * 0.003:
        print(f"warning: clock {hz} Hz, not 50 MHz: every rate scales", file=sys.stderr)
    return chip_bench(chip), chip


def chip_bench(chip):
    """fpga._Bench (the async bench API over pemu_board.Pemu) plus RAM
    access by burst."""
    from . import fpga
    from .hostapi import HostApi
    b = fpga._Bench(chip)
    b.ram_read = HostApi.ram_read.__get__(b)
    b.ram_write = lambda addr, words: _sync(chip.ram_write, addr, words)
    return b


async def _sync(f, *a):
    return f(*a)


def cmd_board(args, out):
    b, chip = board_bench(args.port)
    run = Run(b)
    log = lambda s: print(s, file=out, flush=True)
    if args.what == "amp":
        asyncio.run(amp_start(b, run))
        log(f"I2S out: BCLK pin {BCLK} (JA3), LRCLK pin {WS} (JA4), DIN pin {DIN} (JA7); "
            f"fs {FS:.1f} Hz; left 762.9 Hz, right 1525.9 Hz (the amp plays (L+R)/2). "
            "Runs from the packet RAM with no host; reset or `stop` to end.")
        return 0
    if args.what == "mclk":
        async def go():
            await b.setup(E_MCLK, program("mclk"), 0, mclk_config())
            await run.start(1 << E_MCLK)
        asyncio.run(go())
        log(f"MCLK running alone: {CLK_HZ / MCLK_PERIOD / 1e6:.1f} MHz square wave on pin {MCLK} "
            "(JB4). Stop: `board stop` or the centre button.")
        return 0
    if args.what == "midi":
        return board_midi(b, run, args, log)
    if args.what == "stop":
        asyncio.run(run.stop(7))
        log("engines stopped")
        return 0
    chip_id = asyncio.run(shield_start(b, run, i2c_clkdiv=49, wait_s=time.sleep, mic=args.mic,
                                       log=log))
    if chip_id >> 8 != 0xA0:
        return 1
    log(f"tone playing on LINE OUT and headphones (MCLK pin {MCLK} = JB4, 12.5 MHz)")
    if args.what == "capture":
        asyncio.run(capture_start(b, run))
        time.sleep(0.05)
        rx = asyncio.run(b.ram_read(RX_ADDR, RX_WORDS))
        left, right = [s16(w) for w in rx[0::2]], [s16(w) for w in rx[1::2]]
        log(f"captured {len(left)} frames: left {tone_freq(left):.1f} Hz peak {max(map(abs, left))}, "
            f"right {tone_freq(right):.1f} Hz peak {max(map(abs, right))}")
        if args.save:
            import json
            with open(args.save, "w") as f:
                json.dump({"fs": FS, "left": left, "right": right}, f)
    return 0


def midi_to_event(msg):
    """A mido message -> ('on'|'off'|'pc', note, velocity) or None."""
    if msg.type == "note_on":
        return ("on" if msg.velocity else "off", msg.note, msg.velocity)
    if msg.type == "note_off":
        return ("off", msg.note, 0)
    if msg.type == "program_change":
        return ("pc", msg.program, 0)
    return None


def board_midi(b, run, args, log, port_factory=None):
    """Play Chronium from a USB-MIDI keyboard. Needs mido 1.3.3 and
    python-rtmidi 1.5.8 (both MIT licence, PyPI):
    pip install mido==1.3.3 python-rtmidi==1.5.8"""
    if args.shield:
        chip_id = asyncio.run(shield_start(b, run, i2c_clkdiv=49, wait_s=time.sleep, log=log))
        if chip_id >> 8 != 0xA0:
            return 1
    else:
        asyncio.run(b.write(A_PIN_OE, OE_MASK))
    syn = Synth(b, run, args.instrument)
    t = time.perf_counter()
    n = asyncio.run(syn.start())
    log(f"instrument {args.instrument} loaded: {n} host writes, {(time.perf_counter() - t) * 1e3:.1f} ms")
    if port_factory is None:
        import mido
        names = mido.get_input_names()
        if not names:
            log("no MIDI input found: plug the keyboard in")
            return 1
        name = args.midi_port or names[0]
        port_factory = lambda: mido.open_input(name)
        log(f"MIDI in: {name}. Keys 92-96 (top C down) or program change 0-4 switch "
            "square/pulse/triangle/drum/arp. The Mac reads the keys and loads programs; "
            "Chronium makes every sample. Ctrl-C to stop.")
    lat = []
    try:
        with port_factory() as port:
            for msg in port:
                ev = midi_to_event(msg)
                if not ev:
                    continue
                t0 = time.perf_counter()
                asyncio.run(midi_events(b, syn, [ev], log=log, clock=time.perf_counter))
                if ev[0] == "on" and ev[1] not in SWITCH_KEYS:
                    lat.append(time.perf_counter() - t0)
                    if len(lat) % 10 == 0:
                        s = sorted(lat)
                        log(f"key -> writes done: median {s[len(s) // 2] * 1e3:.2f} ms, "
                            f"max {s[-1] * 1e3:.2f} ms over {len(s)} notes (+ <= 41 us on chip)")
    except KeyboardInterrupt:
        pass
    asyncio.run(run.stop(1 << E_I2S))
    return 0


def main(argv=None, out=sys.stdout):
    p = argparse.ArgumentParser(prog="python3 -m pemu.audio_shield")
    sub = p.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("sim")
    sp.add_argument("--midi", action="store_true", help="the MIDI synth checks instead (60 s)")
    bp = sub.add_parser("board")
    bp.add_argument("what", choices=["amp", "shield", "capture", "mclk", "midi", "stop"])
    bp.add_argument("--shield", action="store_true", help="midi: set up the SGTL5000 first")
    bp.add_argument("--midi-port", help="midi: input port name (default: the first one)")
    bp.add_argument("--instrument", default="square")
    bp.add_argument("--port")
    bp.add_argument("--mic", action="store_true", help="ADC from the mic pads, not LINE IN")
    bp.add_argument("--save", help="capture: write the samples to this JSON file")
    args = p.parse_args(argv)
    return cmd_sim(args, out) if args.cmd == "sim" else cmd_board(args, out)


if __name__ == "__main__":
    sys.exit(main())
