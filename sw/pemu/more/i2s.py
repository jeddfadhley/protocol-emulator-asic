"""I2S: the chip as a stereo audio source for a DAC.

I2S (Philips, 1986) carries digital audio on three wires: a bit clock
(BCLK), a word select (WS, also called LRCLK: low = left channel, high =
right) and serial data (SD). Each sample is sent MSB first; the transmitter
changes SD and WS on the falling edge of BCLK and the receiver samples on
the rising edge. WS changes one bit clock before the MSB of each word, so
the last bit of every word (its LSB) already goes out with the next
channel's WS level. Here samples are 16 bits and a stereo frame is 32 bit
clocks.

The firmware (sw/programs/i2s.pasm) plays samples from the packet RAM:
the DMA channel runs as a ring over all 128 words (64 stereo frames) and
loops forever without the host; or the host refills one half while the
other half plays; or a one-shot DMA plays N words and stops.

`Dac` is an I2S receiver written from the specification, independent of
the firmware: it watches the pins, decodes words only after it has seen a
WS edge, checks that each word has exactly 16 bits, measures the bit and
frame clocks, and checks the spec's timing rules (BCLK high and low at
least 0.35 T, SD/WS set up at least 0.2 T before the rising edge and held
after it).
"""

import math

from ..host import EngineConfig
from ..periph import bit
from . import program

BCLK = 8            # uo_out[0]
WS = 9              # uo_out[1]
SD = 10             # uo_out[2]
CLKDIV = 15         # 2 ticks of 16 clocks per bit: BCLK 1.5625 MHz, fs 48.828 kHz at 50 MHz
BIT_CLOCKS = 2 * (CLKDIV + 1)
FRAME_CLOCKS = 32 * BIT_CLOCKS
RAM_WORDS = 128


class Dac:
    """An I2S receiver (a monitor: it only watches the wires)."""

    def __init__(self, bclk=BCLK, ws=WS, sd=SD, bits=16):
        self.bclk, self.ws, self.sd, self.bits = bclk, ws, sd, bits
        self.t = 0
        self.prev = None
        self.synced = False
        self.chan, self.word, self.n = None, 0, 0
        self.prev_ws = None
        self.words = []              # (channel 'L'/'R', value, time of its last bit)
        self.rises = []              # times of rising BCLK edges
        self.last_rise = self.last_fall = -10**9
        self.last_change = -10**9
        self.highs, self.lows = [], []
        self.ws_edges = []           # times of WS changes seen at a rising edge
        self.errors = []

    def step(self, wires):
        self.t += 1
        now = (bit(wires, self.bclk), bit(wires, self.ws), bit(wires, self.sd))
        if self.prev is None:
            self.prev = now
            return
        clk0, ws0, sd0 = self.prev
        if (ws0, sd0) != now[1:]:
            self.last_change = self.t        # a change in the clock of a rise fails the setup check
        if now[0] != clk0:
            if now[0]:
                self.lows.append(self.t - self.last_fall)
                self._rise(now[1], now[2])
            else:
                self.highs.append(self.t - self.last_rise)
                self.last_fall = self.t
        self.prev = now

    def _rise(self, ws, sd):
        if self.rises:
            period = self.t - self.rises[-1]
            if self.t - self.last_change < 0.2 * period:
                self.errors.append(f"t={self.t}: setup {self.t - self.last_change} clocks < 0.2 T")
        self.rises.append(self.t)
        self.last_rise = self.t
        if self.prev_ws is not None and ws != self.prev_ws:
            self.ws_edges.append(self.t)
            # this bit is the LSB of the word for the old channel
            if self.synced:
                self.word = (self.word << 1) | sd
                self.n += 1
                if self.n != self.bits:
                    self.errors.append(f"t={self.t}: {self.n}-bit word")
                self.words.append(("R" if self.prev_ws else "L", self.word & 0xFFFF, self.t))
            self.synced = True
            self.word, self.n = 0, 0
        elif self.synced:
            self.word = (self.word << 1) | sd
            self.n += 1
        self.prev_ws = ws

    def frames(self):
        """(left, right) pairs, starting with the first left word."""
        w = self.words
        i = next(k for k, x in enumerate(w) if x[0] == "L")
        out = []
        for k in range(i, len(w) - 1, 2):
            assert w[k][0] == "L" and w[k + 1][0] == "R", (k, w[k], w[k + 1])
            out.append((w[k][1], w[k + 1][1]))
        return out

    def check_timing(self, bit_clocks):
        assert not self.errors, self.errors[:5]
        periods = {b - a for a, b in zip(self.rises, self.rises[1:])}
        assert periods <= {bit_clocks} or not periods, periods
        assert min(self.highs) >= 0.35 * bit_clocks and min(self.lows[1:]) >= 0.35 * bit_clocks


def samples(n, seed=0):
    """n words of test audio: left a sine, right a falling ramp, every word
    different from its neighbours so order and continuity are checkable."""
    out = []
    for i in range(n // 2):
        left = int(round(12000 * math.sin(2 * math.pi * (i + seed * 7) / 37))) & 0xFFFF
        right = (0x7000 - 811 * i - 4099 * seed) & 0xFFFF
        out += [left, right]
    return out


def config(clkdiv=CLKDIV):
    return EngineConfig(clkdiv=clkdiv, out_base=SD, set_base=SD, set_count=1, side_base=BCLK,
                        autopull=True, pull_thresh=16)


async def i2s_setup(b, words, count=255):
    await b.setup(0, program("i2s"), 0, config())
    await b.ram_write(0, words)
    dac = b.monitor(Dac())
    await b.dma(0, 0, count)
    await b.start(1)
    return dac


def pairs(words):
    return [(words[k], words[k + 1]) for k in range(0, len(words), 2)]


# ----- scenarios -----

async def i2s(b):
    """Play the 64-frame ring twice with no host involvement: every sample
    arrives in order, left then right, across both wraps of the ring, at
    exactly 32 x 32 clocks per frame (48.828 kHz at 50 MHz)."""
    words = samples(RAM_WORDS)
    dac = await i2s_setup(b, words)
    await b.run(2 * 64 * FRAME_CLOCKS + 8 * FRAME_CLOCKS)
    got = dac.frames()
    assert dac.words[0][0] == "L" and dac.words[0][1] == words[0], dac.words[:2]   # nothing lost at the start
    want = pairs(words) * 3
    assert len(got) >= 2 * 64 + 4, len(got)
    assert got == want[:len(got)], next(i for i, (g, w) in enumerate(zip(got, want)) if g != w)
    dac.check_timing(BIT_CLOCKS)
    lefts = [t for c, _, t in dac.words if c == "L"]
    assert {b_ - a for a, b_ in zip(lefts, lefts[1:])} == {FRAME_CLOCKS}
    # WS: low for 32 bits, high for 32, changing on a rising edge every 16 bits
    assert {b_ - a for a, b_ in zip(dac.ws_edges, dac.ws_edges[1:])} == {16 * BIT_CLOCKS}


async def i2s_stream(b):
    """Endless playback: the host follows the DMA address and refills the
    half of the ring that has just been played, so 2.5 rings of different
    audio play without a gap. This one does depend on the host: it polls
    every ~2000 clocks and must write each 64-word half before the DMA comes
    back to it, 32 frames (0.65 ms) after it was freed; it starts within a few
    words of that and, over SPI, writes the half in about a third of it."""
    blocks = [samples(RAM_WORDS, seed) for seed in range(3)]
    stream = blocks[0] + blocks[1] + blocks[2][:64]
    dac = await i2s_setup(b, blocks[0])
    for k, half in enumerate([(1, 0), (1, 1), (2, 0)]):
        blk, h = half
        # wait until the DMA has fetched all of this half (it reads the other one)
        while True:
            addr, _ = await b.dma_state(0)
            if (addr >= 64) == (h == 0) and (addr % 64) < 24:
                break
            await b.run(2000)
        await b.ram_write(64 * h, blocks[blk][64 * h:64 * h + 64])
        addr, _ = await b.dma_state(0)
        assert (addr >= 64) == (h == 0), "the host was too slow: the DMA reached the half being written"
    await b.run_until(lambda: len(dac.words) >= len(stream) + 2, limit=200 * FRAME_CLOCKS)
    got = dac.frames()
    assert got[:len(stream) // 2] == pairs(stream), next(
        i for i, (g, w) in enumerate(zip(got, pairs(stream))) if g != w)
    dac.check_timing(BIT_CLOCKS)


async def i2s_oneshot(b):
    """A one-shot sound: DMA COUNT = 20 plays exactly 10 frames, then BCLK
    stops low after a complete right sample (no partial word). A second
    sound started later continues without a glitch: the DAC stays in sync."""
    first, second = samples(20, 1), samples(12, 2)
    dac = await i2s_setup(b, first + second, count=20)
    await b.run(14 * FRAME_CLOCKS)
    assert dac.frames() == pairs(first)
    rises = len(dac.rises)
    await b.run(2 * FRAME_CLOCKS)
    assert len(dac.rises) == rises and bit(b.wires, BCLK) == 0, "BCLK should have stopped"
    assert dac.n == 0, "a partial word was sent"
    await b.dma(0, 20, 12)
    await b.run(8 * FRAME_CLOCKS)
    assert dac.frames() == pairs(first + second)
    assert not dac.errors, dac.errors[:5]


SCENARIOS = [i2s, i2s_stream, i2s_oneshot]
