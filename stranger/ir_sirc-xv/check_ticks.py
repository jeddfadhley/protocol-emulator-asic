"""Extra firmware-only phase sweep. Run from the root with PYTHONPATH=sw."""

import asyncio
import random

from pemu.bench import ModelBench
from pemu.model import Effects

import handin


def check():
    bench = ModelBench()
    asyncio.run(handin.setup(bench))
    engine = bench.core.engines[0]
    code = bench.core.imem[0]
    period = engine.clkdiv + 1
    rng = random.Random(437)
    count = 0
    for corner in ("fast", "slow", "varied"):
        for phase in range(period):
            length = (12, 15, 20)[phase % 3]
            word = rng.getrandbits(length)
            unit = {"fast": 28500, "slow": 31500,
                    "varied": rng.randint(28500, 31500)}[corner]
            # Absolute times at the synchronized input. Vary start phase by
            # one clock per frame. A constant synchronizer latency shifts
            # all edges together and is covered by sweeping that phase.
            start = 6000 + phase
            changes = []
            for i in range(-1, length):
                duration = 4 if i < 0 else 1 + ((word >> i) & 1)
                if corner == "varied":
                    # Each edge gets up to 12 us of jitter. Bias the rising
                    # edge by up to 36 us so both runs stay within +/-60 us.
                    error = rng.randint(-1800, 1800)
                    jitter = rng.randint(-600, 600)
                    error += rng.randint(-600, 600)
                else:
                    error = 3000 if (phase + i) % 2 else -3000
                    jitter = 0
                changes.append((start + jitter, 0))
                changes.append((start + duration * unit + error, 1))
                start += (duration + 1) * unit
            # Stop 3 ms after the last rising edge. Collect pushes directly,
            # omitting inter-tick clocks and the host for this test alone.
            engine.restart()
            words = []
            tick, level = 0, 1
            for end, new_level in changes + [(changes[-1][0] + 150000, 1)]:
                while tick < end:
                    effects = Effects()
                    engine.execute(level << 8, 0, code, effects)
                    assert not (effects.out_mask or effects.oe_mask)
                    if effects.rx_push is not None:
                        words.append(effects.rx_push)
                    tick += period
                level = new_level
            expected = [word >> 7, (length << 7) | (word & 127)]
            assert words == expected, (corner, phase, length, word, words, expected)
            count += 1
    print(f"{count} frames OK, {period} starting phases per timing case")


if __name__ == "__main__":
    check()
