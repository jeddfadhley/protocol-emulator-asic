"""Autobaud test bench: a UART sender with an arbitrary (non-integer) bit
period, a rate error and edge jitter, and the scenario that runs
sw/programs/autobaud.pasm against it on any bench (model or RTL).

All times are in clocks of the chip (50 MHz in the docs). The sender's edges
are real numbers; the pin changes at the first clock at or after each edge,
so a non-integer period is reproduced to within one clock, as on a real pin
sampled by the chip's synchroniser.
"""

import math
import random

from .host import EngineConfig
from .model import R_STATUS, engine_base

RX_PIN = 11          # ui_in[3], the Tiny Tapeout UART RX convention
RX_UI_BIT = RX_PIN - 8
CLK_HZ = 50e6


def frame_bits(byte):
    return [0] + [(byte >> i) & 1 for i in range(8)] + [1]


def edges_for(stream, period, jitter=0.0, rng=None, gaps=None, start=0.0):
    """Edges (time, level) of 8N1 frames for `stream`, back to back.

    period: the sender's bit time in clocks (a float). jitter: each edge
    moves by a uniform random amount in [-jitter, +jitter] clocks. gaps:
    optional {index: idle bit times after frame index}."""
    rng = rng or random.Random(0)
    gaps = gaps or {}
    t = start
    level = 1
    out = []
    starts = []
    for i, byte in enumerate(stream):
        starts.append(t)
        for bit in frame_bits(byte):
            if bit != level:
                j = rng.uniform(-jitter, jitter) if jitter else 0.0
                out.append((t + j, bit))
                level = bit
            t += period
        t += gaps.get(i, 0) * period
    return out, t, starts


class EdgeSource:
    """A ui_in device that replays a list of (time, level) edges. Time 0 is
    the first clock after arm() (plus `delay`); before that the line is idle
    high. An edge at time t sets the level from the first step at or after t."""

    def __init__(self):
        self.edges = []
        self.n = 0
        self.t0 = None
        self.i = 0
        self.level = 1
        self.end = math.inf

    def arm(self, edges, end, delay=0):
        self.edges = sorted(edges)
        self.t0 = self.n + 1 + delay     # time 0 is the next step
        self.i = 0
        self.end = end

    @property
    def done(self):
        return self.t0 is not None and self.n - self.t0 > self.end

    def step(self, wires):
        self.n += 1
        if self.t0 is not None:
            t = self.n - self.t0
            while self.i < len(self.edges) and self.edges[self.i][0] <= t:
                self.level = self.edges[self.i][1]
                self.i += 1
        return self.level


def config():
    return EngineConfig(clkdiv=0, in_base=RX_PIN, in_right=True, pull_thresh=8)


async def run(b, program, period, data, jitter=0.0, gap_after_sync=0, seed=1, probe=None):
    """Send 0x55 then `data` at `period` clocks per bit; return the words the
    engine produced (period first, then one per byte) and the RX level left."""
    rng = random.Random(seed)
    src = b.ui(EdgeSource(), RX_UI_BIT)
    n = 1 + len(data)
    await b.setup(0, program, 0, config())
    await b.dma(0, 0, n, rx=True)
    await b.start(1)
    await b.run(20)
    # a random sub-clock phase for the whole stream
    edges, end, starts = edges_for([0x55] + list(data), period, jitter, rng,
                           {0: gap_after_sync}, start=rng.random())
    src.arm(edges, end + 2 * period, delay=50)
    if probe is not None:
        probe.attach(b, src, program, starts[1:], period)
    await b.run_until(lambda: src.done, limit=int(end + 4 * period) + 1000)
    await b.run(200)
    words = await b.ram_read(0, n)
    status = await b.read(engine_base(0) + R_STATUS, pop=False)
    return words, (status >> 8) & 7


def tolerance(jitter):
    """Bound on |reported - true period|: round(D/8) is within 1/2 of D/8,
    and D is within 1 clock plus the jitter of two edges of 8 T."""
    return 0.5 + (1 + 2 * jitter) / 8


class SampleProbe:
    """Model bench only: records where in each data bit the engine's
    `in pins, 1` sampled, as margins in clocks to the bit's nominal (jitter
    free) start and end. A monitor runs after the ui devices in a clock, and
    the engine's PIN_IN then holds the level the device gave 3 clocks
    earlier (calibrated on sw/pemu/bench.py's ModelBench)."""

    LAG = 3

    def __init__(self):
        self.samples = []   # (frame, bit, margin_start, margin_end)

    def attach(self, b, src, program, frame_starts, period):
        from .asm import assemble
        self.core, self.src, self.starts, self.period = b.core, src, frame_starts, period
        word = assemble("in pins, 1").code[0]
        self.idx = program.code.index(word)
        b.monitor(self)

    def step(self, wires):
        e = self.core.engines[0]
        if e.pc != self.idx or e.delay:
            return
        t = self.src.n - self.LAG - self.src.t0
        k = len(self.samples)
        f, bit = divmod(k, 8)
        if f >= len(self.starts):
            return
        start = self.starts[f] + (bit + 1) * self.period
        self.samples.append((f, bit, t - start, start + self.period - t))

    def min_margin(self):
        return min(min(a, b) for _, _, a, b in self.samples)


# ----- sweep (python3 -m pemu.autobaud matrix|ceiling [-j 4]) -----

BAUDS = [1200, 2400, 4800, 9600, 19200, 38400, 57600, 115200, 230400, 460800,
         921600, 1_000_000, 1_500_000, 2_000_000, 2_500_000, 3_000_000,
         3_125_000, 3_500_000, 4_000_000, 4_500_000]


def _case(args):
    import asyncio
    from .bench import ModelBench
    from .scenarios import program
    baud, err, jitter_kind, gap, seed = args
    period = CLK_HZ / (baud * (1 + err))     # the sender's real bit time
    jitter = {"none": 0.0, "1clk": 1.0, "2pct": 0.02 * period}[jitter_kind]
    rng = random.Random(repr(args))
    nbytes = 3 if baud < 19200 else 12
    data = [rng.randrange(256) for _ in range(nbytes)]
    probe = SampleProbe()
    words, level = asyncio.run(run(ModelBench(), program("autobaud"), period, data,
                                   jitter, gap, seed, probe))
    return dict(baud=baud, err=err, jitter=jitter_kind, gap=gap, seed=seed,
                period=period, reported=words[0], period_err=words[0] - period,
                ok=words[1:] == data and level == 0,
                bad_bytes=sum(a != b for a, b in zip(words[1:], data)),
                min_margin=probe.min_margin() if probe.samples else None)


def matrix_cases():
    return [(baud, err, jk, gap, seed) for baud in BAUDS for err in (-0.02, 0.0, 0.02)
            for jk in ("none", "1clk", "2pct") for gap in (0, 10) for seed in (1, 2)]


def ceiling_cases():
    # bit times 8.0 to 20.0 clocks in 0.1 steps (6.25 to 2.5 Mbaud at 50 MHz)
    return [(CLK_HZ / (k / 10), 0.0, jk, gap, seed) for k in range(80, 201)
            for jk in ("none", "1clk") for gap in (0, 10) for seed in range(8)]


def main(argv=None):
    import argparse
    import json
    from multiprocessing import Pool
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("what", choices=["matrix", "ceiling"])
    ap.add_argument("-j", type=int, default=4)
    ap.add_argument("-o", help="write every case as JSON")
    a = ap.parse_args(argv)
    cases = matrix_cases() if a.what == "matrix" else ceiling_cases()
    with Pool(a.j) as p:
        res = p.map(_case, cases, chunksize=1 if a.what == "matrix" else 8)
    if a.o:
        with open(a.o, "w") as f:
            json.dump(res, f, indent=0)
    if a.what == "matrix":
        print(f"{'baud':>9} {'T clk':>9} {'cases':>5} {'pass':>4} {'max|dT| clk':>11} "
              f"{'min margin %T':>13}")
        for baud in BAUDS:
            rs = [r for r in res if r["baud"] == baud]
            print(f"{baud:>9} {CLK_HZ / baud:>9.2f} {len(rs):>5} {sum(r['ok'] for r in rs):>4} "
                  f"{max(abs(r['period_err']) for r in rs):>11.3f} "
                  f"{100 * min(r['min_margin'] / r['period'] for r in rs):>13.1f}")
    else:
        for jk in ("none", "1clk"):
            for gap in (0, 10):
                rs = [r for r in res if r["jitter"] == jk and r["gap"] == gap]
                periods = sorted({round(r["period"], 3) for r in rs})
                good = [p for p in periods
                        if all(r["ok"] for r in rs if round(r["period"], 3) >= p)]
                low = good[0] if good else None
                print(f"jitter {jk:>4} gap {gap:>2} bits: every case passes for T >= {low} clocks"
                      f" ({CLK_HZ / low / 1e6:.2f} Mbaud at 50 MHz)" if low else "none")


if __name__ == "__main__":
    main()
