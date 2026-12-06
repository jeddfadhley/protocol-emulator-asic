"""Record and replay: the chip learns a signal it was never programmed for.

`record` (engine 0) captures any digital signal into the packet RAM, edge by
edge, exact to the tick. `replay` (engine 1) plays it back from the RAM by
DMA, with every edge on the recorded tick. The host only points the two DMA
channels at the same RAM words; it never reads or moves the recording.

So PEMU can speak a protocol nobody has written firmware for, as long as it
has heard it once: a TV remote, a garage door, a sensor's odd handshake.
(A real infrared remote also needs its 38 kHz carrier: `replay_ir` adds it.)

Pins: input = ui_in[1] (pin 9); output = uo_out[0] (pin 8).
"""

import random

from ..host import EngineConfig
from . import program

SIG_IN = 9          # ui_in[1]
SIG_OUT = 8         # uo_out[0]
MIN_GAP = 8         # ticks between edges: replay's minimum (record takes 6)
SYNC = 2            # the input synchronizer's delay, in clocks


class Source:
    """Drives a ui pin with a list of edge times (clocks after `go`)."""

    def __init__(self, level, edges):
        self.level0, self.edges = level, list(edges)
        self.go, self.t, self.level, self.done = False, 0, level, False

    def step(self, wires):
        if self.go:
            if self.edges and self.t == self.edges[0]:
                self.edges.pop(0)
                self.level ^= 1
            self.done = not self.edges
            self.t += 1
        return self.level


class EdgeLog:
    """Logs (clock, level) of every change on one wire."""

    def __init__(self, pin, bench):
        self.pin, self.bench = pin, bench
        self.last, self.log = None, []

    def step(self, wires):
        v = (wires >> self.pin) & 1
        if v != self.last:
            self.log.append((self.bench.cycles, v))
            self.last = v


def random_signal(n, rng, gap_min=MIN_GAP, gap_max=400):
    """n edges with random gaps (clocks): a protocol nobody has seen."""
    t, edges = 0, []
    for _ in range(n):
        t += rng.randint(gap_min, gap_max)
        edges.append(t)
    return edges


def rec_cfg(clkdiv=0):
    return EngineConfig(clkdiv=clkdiv, in_base=SIG_IN, autopush=True, push_thresh=16)


def play_cfg(clkdiv=0):
    return EngineConfig(clkdiv=clkdiv, out_base=SIG_OUT, out_count=1, out_right=True,
                        autopull=True)


async def record_and_replay(b, level, edges, clkdiv=0, words=128):
    """Record `edges` (clock times) starting at `level`, then replay them.
    Returns (input edge clocks, output edge log, number of words)."""
    src = b.ui(Source(level, edges), SIG_IN - 8)
    await b.setup(0, program("record"), 0, rec_cfg(clkdiv))
    await b.dma(0, 0, words, rx=True)
    await b.start(1)
    t0 = b.cycles
    src.go = True
    await b.run_until(lambda: src.done, limit=2_000_000)
    await b.run(8 * (clkdiv + 1))
    addr, _ = await b.dma_state(0)
    await b.start(0)                                  # stop the recorder

    # Replay: the same RAM words, the other engine. The host does not read them.
    log = b.monitor(EdgeLog(SIG_OUT, b))
    await b.setup(1, program("replay"), 32, play_cfg(clkdiv))
    await b.dma(1, 0, addr)
    await b.run(1)
    before = log.log[-1][1]                       # the pin before replay starts
    await b.start(2)
    want = len(edges) + 1 + (before != level)     # + the log's first entry
    await b.run_until(lambda: len(log.log) >= want, limit=2_000_000)
    await b.run(8 * (clkdiv + 1))
    assert len(log.log) == want, "extra edges"
    # (when the level was set, the level), then one entry per replayed edge
    return [t0 + 1 + e for e in edges], [log.log[-len(edges) - 1]] + log.log[-len(edges):], addr


def intervals(times):
    return [b - a for a, b in zip(times, times[1:])]


async def replay(b):
    """A random signal nobody has written firmware for: 100 edges, gaps of
    8-400 clocks. Played back, every interval is exact to the clock, and
    the level is right."""
    rng = random.Random(7)
    edges = random_signal(100, rng)
    src_times, out, n = await record_and_replay(b, 1, edges)
    assert n == 101, n
    out_times = [t for t, _ in out[1:]]           # after the initial level
    assert out[0][1] == 1, out[:3]                # starts at the recorded level
    assert intervals(out_times) == intervals(src_times), \
        [(a, c) for a, c in zip(intervals(out_times), intervals(src_times)) if a != c][:5]
    assert [v for _, v in out[1:]] == [k % 2 for k in range(len(edges))], out[1:5]


async def replay_min_gap(b):
    """The tightest signal it can take: edges exactly 8 clocks apart, then
    9, 10 and back. Every interval is still exact; and starting low."""
    edges, t = [], 0
    for k in range(60):
        t += MIN_GAP + (k % 3)
        edges.append(t)
    src_times, out, _ = await record_and_replay(b, 0, edges)
    out_times = [t for t, _ in out[1:]]
    assert out[0][1] == 0 and out[1][1] == 1, out[:3]
    assert intervals(out_times) == intervals(src_times)


async def replay_slow(b):
    """CLKDIV 9: one tick is 10 clocks, so a 128-word recording spans up
    to 6.5 s at 50 MHz. Edges on arbitrary clocks are kept to within one
    tick, and the error never accumulates over 40 edges."""
    rng = random.Random(11)
    edges = random_signal(40, rng, 60, 4000)
    src_times, out, _ = await record_and_replay(b, 1, edges, clkdiv=9)
    out_times = [t for t, _ in out[1:]]
    off = out_times[0] - src_times[0]
    err = [o - s - off for o, s in zip(out_times, src_times)]
    assert all(abs(e) <= 10 for e in err), err


SCENARIOS = [replay, replay_min_gap, replay_slow]


# ----- a learning infrared remote -----

IR_RX = 10                 # ui_in[2]: the IR receiver that hears the LED
# Real silicon: CLKDIV 657 for the carrier (38 kHz), 42.75 ticks per NEC unit.
# Here, to keep the simulation short: 2 clocks per tick, 32 ticks per unit.
CAR_DIV = 1
UNIT = 64                  # clocks per NEC unit (562.5 us on a real remote)


class IrReceiver:
    """An IR receiver module (TSOP382xx) facing the LED on `led`: its output
    is low while it sees the carrier (light within the last 1.5 periods)."""

    def __init__(self, led, window):
        self.led, self.window, self.lit = led, window, 10**9
        self.t, self.rises, self._prev = 0, [], 0

    def step(self, wires):
        v = (wires >> self.led) & 1
        self.lit = 0 if v else self.lit + 1
        if v and not self._prev:
            self.rises.append(self.t)
        self._prev, self.t = v, self.t + 1
        return 0 if self.lit < self.window else 1

    def periods(self):
        """Carrier periods (clocks between rising edges inside a burst)."""
        return [b - a for a, b in zip(self.rises, self.rises[1:]) if b - a < 4 * self.window]


async def replay_ir(b):
    """A learning remote. An NEC remote's frame (as an IR receiver module
    outputs it) is recorded; engine 0 then switches to the NEC receiver
    program, and engine 1 replays the recording through an IR LED with the
    carrier, into a receiver module that faces the LED. The chip's own NEC
    receiver decodes the button: the chip learned it and said it back."""
    from ..periph_ext import NecRemote
    from ..host import EngineConfig as Cfg
    # lead: idle time for the setup below, which is slow over SPI
    remote = b.ui(NecRemote(UNIT, [("frame", 0xEF, 0x5A), ("repeat",)], lead=300), SIG_IN - 8)
    await b.setup(0, program("record"), 0, rec_cfg(CAR_DIV))
    await b.dma(0, 0, 128, rx=True)
    await b.start(1)
    await b.run_until(lambda: remote.done, limit=200_000)
    addr, _ = await b.dma_state(0)
    await b.start(0)
    await b.dma(0, addr, 0)                          # recorder's DMA off
    assert addr == 1 + 68 + 4, addr                  # level, frame, repeat code

    rx = b.ui(IrReceiver(SIG_OUT, 3 * (CAR_DIV + 1)), IR_RX - 8)
    await b.setup(0, program("nec_ir"), 0,
                  Cfg(clkdiv=UNIT // 8 - 1, in_base=IR_RX, jmp_pin=IR_RX, in_right=True,
                      autopush=True, timeout=80))
    await b.setup(1, program("replay_ir"), 32,
                  Cfg(clkdiv=CAR_DIV, side_base=SIG_OUT, out_right=True))
    await b.dma(1, 0, addr)
    await b.start(3)
    words = await b.drain(0, 4)
    assert words[:2] == [0xEF | 0x10 << 8, 0x5A | 0xA5 << 8], [hex(w) for w in words]
    assert words[2:] == [0, 0], words                # the repeat code
    # the carrier is exactly 2 ticks per period: 38.0 kHz at CLKDIV 657
    assert set(rx.periods()) == {2 * (CAR_DIV + 1)}, set(rx.periods())


SCENARIOS.append(replay_ir)
