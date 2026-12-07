"""Wiegand card readers (door access control), received by the chip.

A Wiegand reader has two signal lines, D0 and D1, both normally high. To
send a card number it pulls one of them low for about 50 microseconds per
bit: D0 for a 0, D1 for a 1, with 1-2 ms between pulses. Nothing marks the
end of a card; the receiver decides the frame is over when the lines have
been quiet for a while (here 25 ms).

The most common format is 26-bit "H10301": an even-parity bit, an 8-bit
facility (site) code, a 16-bit card number and an odd-parity bit. The first
parity bit covers the first 12 data bits, the last one the last 12. A
34-bit format works the same way with a 16-bit facility code.

The chip (sw/programs/wiegand.pasm) only collects bits and counts them; the
host splits the bits into facility and card number and checks the parity,
like the controller of a real access system. The reader model below sends
from a list of bits with configurable pulse widths and gaps and knows
nothing about the firmware.
"""

import random

from ..host import EngineConfig
from . import program

D0_UI = 0               # D0 on ui_in[0] (pin 8), D1 on ui_in[1] (pin 9)
D0_PIN = 8 + D0_UI
D1_PIN = D0_PIN + 1

REAL_CLKDIV = 49        # 1 us ticks at 50 MHz
WG_DIV = 0              # the scenarios run 50x faster: one "microsecond" = 1 clock
WG_US = WG_DIV + 1      # clocks per (scaled) microsecond
FRAME_GAP_US = 25_000   # TIMEOUT in ticks: quiet this long ends a frame


# ----- formats (host side) -----

def parity_even(bits):
    return sum(bits) & 1          # the bit that makes the count of ones even


def h10301(facility, card):
    """26-bit H10301 frame as a bit list (first bit sent first)."""
    data = [(facility >> (7 - i)) & 1 for i in range(8)] + [(card >> (15 - i)) & 1 for i in range(16)]
    return [parity_even(data[:12])] + data + [1 - parity_even(data[12:])]


def wiegand34(facility, card):
    """34-bit frame: even parity, 16-bit facility, 16-bit card, odd parity."""
    data = [(facility >> (15 - i)) & 1 for i in range(16)] + [(card >> (15 - i)) & 1 for i in range(16)]
    return [parity_even(data[:16])] + data + [1 - parity_even(data[16:])]


def decode_card(bits):
    """(facility, card, parity_ok) for a 26- or 34-bit frame."""
    n = len(bits)
    if n == 26:
        fbits = 8
    elif n == 34:
        fbits = 16
    else:
        raise ValueError(f"unknown Wiegand format: {n} bits")
    data = bits[1:-1]
    half = len(data) // 2
    ok = (sum(bits[:1 + half]) % 2 == 0) and (sum(bits[1 + half:]) % 2 == 1)
    value = lambda bs: int("".join(map(str, bs)), 2)   # noqa: E731
    return value(data[:fbits]), value(data[fbits:]), ok


def split_frames(words):
    """Turn the chip's RX words into a list of bit lists (see wiegand.pasm)."""
    frames, cur = [], []
    for w in words:
        if not w & 0x8000:
            cur.append(w)
            continue
        n = 0xFFFF - w
        assert cur and len(cur) == n // 15 + 1, (n, cur)
        bits = []
        for i, d in enumerate(cur):
            k = 15 if i < len(cur) - 1 else n - 15 * i
            assert d >> k == 0, f"stray bits in word {d:#06x}"
            bits += [(d >> (k - 1 - j)) & 1 for j in range(k)]
        frames.append(bits)
        cur = []
    assert not cur, "words after the last end word"
    return frames


# ----- the reader -----

class WiegandReader:
    """A card reader driving D0 and D1 (two ui pins; use ports()).

    `frames` is a list of bit lists. `timing(frame, bit)` returns
    (pulse_us, gap_us): how long that bit's pulse lasts and how long the
    lines stay high before the next one. `quiet_us` is the silence after
    each frame. Times are in microseconds, `us` clocks each."""

    def __init__(self, frames, us, timing, quiet_us=30_000):
        self.frames = [list(f) for f in frames]
        self.d0 = self.d1 = 1
        self.go, self.done = False, False
        self.pulses = 0
        self._plan = self._run(us, timing, quiet_us)

    def _run(self, us, timing, quiet_us):
        for _ in range(100 * us):
            yield 1, 1
        for fi, bits in enumerate(self.frames):
            for bi, v in enumerate(bits):
                pulse, gap = timing(fi, bi)
                assert 20 <= pulse <= 100 and 200 <= gap + pulse <= 20_000, (pulse, gap)
                self.pulses += 1
                for _ in range(pulse * us):
                    yield (1, 0) if v else (0, 1)
                for _ in range((gap if bi < len(bits) - 1 else quiet_us) * us):
                    yield 1, 1
        self.done = True
        while True:
            yield 1, 1

    def step(self, wires):
        if self.go:
            self.d0, self.d1 = next(self._plan)

    def ports(self):
        dev = self

        class Port:
            def __init__(self, attr, lead):
                self.attr, self.lead = attr, lead

            def step(self, wires):
                if self.lead:
                    dev.step(wires)
                return getattr(dev, self.attr)

        return Port("d0", True), Port("d1", False)


# ----- scenarios -----

def wiegand_cfg(div=WG_DIV):
    return EngineConfig(clkdiv=div, in_base=D0_PIN, jmp_pin=D1_PIN,
                        autopush=True, push_thresh=15, timeout=FRAME_GAP_US)


async def wiegand_run(b, frames, timing, nwords, div=WG_DIV):
    us = div + 1
    reader = WiegandReader(frames, us, timing)
    d0, d1 = reader.ports()
    b.ui(d0, D0_UI)
    b.ui(d1, D0_UI + 1)
    await b.setup(0, program("wiegand"), 0, wiegand_cfg(div))
    await b.dma(0, 0, 32, rx=True)                 # everything goes to the packet RAM
    await b.start(1)
    await b.run(50)
    reader.go = True
    await b.run_until(lambda: reader.done, limit=400_000 * us // WG_US)
    addr, _ = await b.dma_state(0)
    assert addr == nwords, (addr, nwords)
    return split_frames(await b.ram_read(0, addr))


async def wiegand(b, div=WG_DIV):
    """A 26-bit H10301 card, a 34-bit card and a 26-bit frame with a flipped
    data bit: all bits and counts arrive, facility and card numbers decode,
    and the host's parity check catches the damaged frame. `div`: CLKDIV,
    WG_DIV (fast) or REAL_CLKDIV (real time at 50 MHz)."""
    good26 = h10301(123, 45678)
    good34 = wiegand34(1234, 56789)
    bad26 = h10301(200, 1001)
    bad26[17] ^= 1                                  # one data bit wrong: odd parity fails
    rng = random.Random(26)
    timing = lambda f, i: (rng.choice([40, 50, 60]), rng.randrange(950, 1500))  # noqa: E731
    frames = await wiegand_run(b, [good26, good34, bad26], timing, nwords=3 + 4 + 3, div=div)
    assert frames == [good26, good34, bad26], frames
    assert decode_card(frames[0]) == (123, 45678, True)
    assert decode_card(frames[1]) == (1234, 56789, True)
    fac, card, ok = decode_card(frames[2])
    assert not ok, "parity error not detected"
    assert (fac, card) == (200, 1001 ^ (1 << (15 - (17 - 9)))), (fac, card)


async def wiegand_timing(b):
    """The limits of the timing: 20 us pulses 200 us apart, 100 us pulses,
    and two 20 ms pauses inside one frame (the longest gap a reader may
    leave): still one 26-bit frame, not three."""
    card = h10301(7, 65535)

    def timing(f, i):
        if i in (5, 18):
            return 100, 20_000 - 100                # a 20 ms bit period
        return (20, 180) if i % 2 else (100, 100)   # 200 us bit periods

    frames = await wiegand_run(b, [card], timing, nwords=3)
    assert frames == [card], frames
    assert decode_card(frames[0]) == (7, 65535, True)


SCENARIOS = [wiegand, wiegand_timing]
