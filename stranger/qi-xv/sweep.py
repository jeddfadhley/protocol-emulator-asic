"""Extra model tests at engine tick resolution. Run with PYTHONPATH=sw.

Sample the wire once per engine tick and run with one model clock per
tick. The synchronizer adds a constant shift, and DMA still has many
clocks between pushes. Use the kit runner for full clock fidelity.
"""
import asyncio
import random

from pemu.bench import ModelBench
from pemu.model import R_CLKDIV, engine_base

import handin
from signals import signal, size


class Line:
    samples = iter(())

    def step(self, wires):
        return next(self.samples, 0)


async def check(cases, rng):
    bench = ModelBench()
    line = bench.ui(Line(), 0)
    await handin.setup(bench)
    stride = bench.core.engines[0].clkdiv + 1
    await bench.write(engine_base(0) + R_CLKDIV, 0)

    edges = signal(cases, rng)
    samples = bytearray()
    for (_, pins), (end, _) in zip(edges, edges[1:]):
        ticks = (end + stride - 1) // stride
        samples.extend(bytes([pins >> 16]) * (ticks - len(samples)))
    line.samples = iter(samples)
    expected = [case[0] for case in cases]
    info = dict(clocks=len(samples), messages=len(cases))
    got = await handin.receive(bench, info)
    assert got == expected, (got, expected)
    assert not bench.core.engines[0].rx_ovf
    words = sum(len(m) + 2 for m in expected)
    assert bench.core.dch[0].addr == words
    return words


async def main():
    rng = random.Random(1729)
    cases = []
    for h in range(256):
        msg = [h] + [rng.randrange(256) for _ in range(size(h))]
        period = [24040, 26040, rng.uniform(24040, 26040)][h % 3]
        jitter = [250, -250, 'random', 0][h % 4]
        gap = [100000, 400000, rng.randint(100000, 400000)][(h // 3) % 3]
        cases.append((msg, period, 11 + h % 15, gap, jitter))
    for start in range(0, len(cases), 10):
        await check(cases[start:start + 10], rng)
    print("All 256 headers passed")

    maximum = [([255] + [v] * 27, 24040, 11, 100000, jitter)
               for v in (0, 255, 85, 170, 128) for jitter in (250, -250)]
    assert await check(maximum, rng) == 300
    print("Ten maximum-size packets passed, 300 DMA words")

    for period, jitter, msg in [(24040, 250, [0, 165]), (26040, -250, [32, 255, 0])]:
        for phase in range(500):
            await check([(msg, period, 11, 100000 + phase, jitter)], rng)
        print(f"All 500 start phases passed at {period / 50} us")


if __name__ == '__main__':
    asyncio.run(main())
