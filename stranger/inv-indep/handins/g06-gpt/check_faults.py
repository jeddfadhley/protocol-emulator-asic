"""Extra tests only. Use PYTHONPATH=sw:stranger/kit from the repository root."""
import asyncio

from pemu.bench import ModelBench
import rxcommon

import handin
import signals


class FixedTime(ModelBench):
    """Model a 204-clock port with a selectable delay after a write commits."""

    def __init__(self, tail):
        super().__init__()
        self.tail = tail

    async def write(self, addr, value):
        await self.run(203 - self.tail)
        await super().write(addr, value)
        await self.run(self.tail)

    async def read(self, addr, pop=True):
        await self.run(201)
        return await super().read(addr, pop)


async def check(label, edges, length, expected=None, tail=None):
    samples = []
    level = 0
    for t, mask in sorted(edges) + [(length, 0)]:
        assert t >= len(samples)
        samples.extend([level << 16] * (t - len(samples)))
        level ^= mask
    bench = ModelBench() if tail is None else FixedTime(tail)
    k = 1 if expected is None else len(expected)
    got, report = await rxcommon.run(bench, samples, 7 << 16, handin, k, 24*k + 64, 6*k + 16)
    assert not report['problems'], report
    # Check the firmware indication independently after the run.
    flags = await bench.flags()
    if expected is None:
        assert got == [] and flags & handin.ERROR, (label, got, flags)
    else:
        assert got == expected and flags & handin.READY, (label, got, flags)
    print(label, 'OK', flush=True)


async def main():
    msgs, edges, n = signals.generate('example')
    await check('idle', [], 5100, [])
    zero = dict(a=0, b=0, s=0)
    await check('constant D', [(i+20, v) for i, v in signals.edges(zero)], 8020, [zero])
    await check('initial high', [(2, 4), (170, 4)] + edges, n)
    await check('extra B in gap', edges + [(6043, 2), (6063, 2)], n)
    await check('extra D', edges + [(200, 4), (250, 4)], n)
    await check('change s', edges + [(3060, 4), (3160, 4)], n)
    await check('parity A', [(i, v) for i, v in edges if not (v == 4 and i > 5400)], n)
    await check('parity B', [(i, v) for i, v in edges if not (v == 4 and 5000 < i < 5500)], n)
    await check('cut off', edges[:-2], n)
    await check('missing reset', edges[:-1], n)
    await check('bad gap', edges, n-9)
    for label, delay in [('D late', 6), ('simultaneous', 20)]:
        await check(label, [(i+delay if i == 623 else i, v) for i, v in edges], n)
    second = [(9000 + round(i*1.02), v) for i, v in signals.edges(msgs[0])]
    await check('two rates', edges + second, 18000)

    # Opposite signs of the full allowed error difference force f = 1.
    point = [(i + 5*(k % 2), v) for k, (i, v) in enumerate(edges)]
    await check('one point', point, n, msgs)
    await check('one short', point, n-1)
    for tail in [0, 8, 16]:
        await check(f'port tail {tail}', [(i-43, v) for i, v in point], n-43, msgs, tail)


if __name__ == '__main__':
    asyncio.run(main())
