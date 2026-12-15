"""Additional engine-only tests. Run with PYTHONPATH=sw python3 stranger/ook/sweep.py."""

import asyncio
import random

from pemu.bench import ModelBench
from pemu.model import Effects

import handin
from generate import waveform


def expected(msg):
    words = [(msg["id"] >> shift) & 15 for shift in (12, 8, 4, 0)]
    words.extend([msg["channel"], msg["rolling"] >> 4, msg["rolling"] & 15,
                  msg["flags"], *msg["data"]])
    total = sum(words)
    return words + [total & 15, (total >> 4) & 15, 0xffff]


async def sweep():
    bench = ModelBench()
    await handin.setup(bench)
    await bench.run(1)  # restart pulse
    engine = bench.core.engines[0]
    code = bench.core.imem[0]
    tick = engine.clkdiv + 1
    rng = random.Random(1024)

    # Repeat all twelve lengths for each corner. Then vary rate, skew and
    # edge jitter continuously. Cover all 1000 phases of the first edge.
    corners = [(rate, skew) for rate in (1003.5, 1044.5) for skew in (-0.1, 0.1)]
    for phase in range(tick):
        n = phase % 12 + 1
        msg = dict(id=rng.randrange(65536), channel=rng.randrange(16),
                   rolling=rng.randrange(256), flags=rng.randrange(16),
                   data=[rng.randrange(16) for _ in range(n)])
        if phase < 96:
            rate, skew = corners[(phase // 12) % 4]
            if phase < 48:
                # Push the on/off skew further in the same direction.
                def jitter(i, value):
                    return (skew / 10) * (1 - 2 * value)
            else:
                # Alternate the sign of jitter at consecutive midpoints.
                def jitter(i, value):
                    return 0.01 if i % 4 < 2 else -0.01
        else:
            rate, skew = rng.uniform(1003.5, 1044.5), rng.uniform(-0.1, 0.1)

            def jitter(i, value):
                return rng.uniform(-0.01, 0.01)

        changes, end = waveform(msg, 2000 + phase, rate, skew, jitter)
        observed = []
        pins = 0
        event = 0
        # Only execute engine ticks. Supply the synchronized level and take
        # pushes immediately. The full runner tests DMA, FIFO and host timing.
        for t in range(tick, end + 250000, tick):
            if event < len(changes) and changes[event][0] + 2 <= t:
                pins = changes[event][1] >> 8
                event += 1
            fx = Effects()
            engine.execute(pins, 0, code, fx)
            assert not (fx.out_mask or fx.oe_mask)
            if fx.rx_push is not None:
                observed.append(fx.rx_push)
        assert observed == expected(msg), (phase, rate, skew, observed, expected(msg))
    print(f"{tick} frames passed at engine tick resolution")


if __name__ == "__main__":
    asyncio.run(sweep())
