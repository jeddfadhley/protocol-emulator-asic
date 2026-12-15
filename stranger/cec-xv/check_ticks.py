"""Supplement the full runner with timing checks on the assembled engine alone.

Run with PYTHONPATH=sw python3 -B stranger/cec/check_ticks.py from the root.
The core runner tests DMA and the host. Here, collect PUSH effects directly.
"""

import asyncio
import copy
import random

from pemu.bench import ModelBench
from pemu.model import Effects

import handin
from sender import FRAMES, waveform


def check(bench, frames, mode, seed):
    changes = waveform(frames, mode, seed)
    wanted = [(byte << 1) | (i == len(frame) - 1)
              for frame in frames for i, byte in enumerate(frame)]
    engine = bench.core.engines[0]
    period = engine.clkdiv + 1
    # Phase is measured at the synchronized input. For fixed timings, two
    # phases give identical tick samples unless an edge lies between them.
    phases = {0, period - 1, seed % period}
    if mode in ("fast", "slow", "nominal"):
        phases.update(t % period for t, _ in changes)

    for phase in sorted(phases):
        e = copy.deepcopy(engine)
        got = []
        tick = phase
        for (_, value), (end, _) in zip(changes, changes[1:]):
            pins = (value >> 16) << 8
            while tick < end:
                fx = Effects()
                e.execute(pins, 0, bench.core.imem[0], fx)
                assert fx.out_mask == fx.oe_mask == 0
                if fx.rx_push is not None:
                    got.append(fx.rx_push)
                tick += period
        assert got == wanted, (mode, seed, phase, got, wanted)
        assert e.pc == 0 and e.armed, (mode, seed, phase, e.pc)
    return len(phases)


def main():
    bench = ModelBench()
    bench.ui_drive = 1
    asyncio.run(handin.setup(bench))
    runs = 0
    for mode in ("fast", "slow", "nominal"):
        runs += check(bench, FRAMES, mode, 42)
    for seed in range(32):
        rng = random.Random(seed)
        sizes = [1, 2, 3, rng.choice([2, 3]), 16]
        rng.shuffle(sizes)
        frames = [[rng.randrange(256) for _ in range(n)] for n in sizes]
        for mode in ("mixed", "random"):
            runs += check(bench, frames, mode, rng.randrange(1 << 32))
    print(f"{runs} five-frame engine replays passed")


if __name__ == "__main__":
    main()
