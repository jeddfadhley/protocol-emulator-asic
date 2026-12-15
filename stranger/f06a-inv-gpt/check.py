"""Additional model checks. Run with PYTHONPATH=sw:stranger/kit."""
import asyncio
import random

from pemu.bench import ModelBench
from rxcommon import run

import handin
from sender import bursts, generate


def shift(changes, start, delta):
    return [(t + (delta if t >= start else 0), v) for t, v in changes]


async def check(name, changes, truth):
    samples = []
    for (t, v), (end, _) in zip(changes, changes[1:]):
        assert end > t
        samples.extend([v << 16] * (end - t))
    got, report = await run(ModelBench(), samples, 3 << 16, handin, len(truth), 100, 20)
    assert not report['problems'], (name, report)
    assert got == truth, (name, got, truth)
    print(name, 'OK', flush=True)


async def main():
    sample = [12, 200]
    b = bursts(sample)
    assert b == [9, 0, 3, 1, 4, 4, 2, 7, 1, 8]
    rng = random.Random(77)

    def send(*groups):
        return generate(groups, 'example', rng)

    s = send(b)
    await check('idle', [(0, 0), (50, 0)], [])
    await check('example', s, [sample])
    for name, bad in [
        ('bad start', [8] + b[1:]),
        ('bad end', b[:-1] + [9]),
        ('six pulses', [11] + b[1:]),
        ('cut off', b[:-1]),
        ('only end', [8]),
        ('middle marker', b[:2] + [8] + b[2:]),
        ('extra symbol', b[:-1] + [0, 8]),
        ('bad check', b[:-2] + [0, 8]),
        ('bad pad', bursts([1])[:-2] + [bursts([1])[-2] | 1, 8]),
        ('no payload', bursts([])),
        ('too long', bursts([0]*16)),
    ]:
        await check(name, send(bad), [])
    await check('all rejected', send(b, bursts([])), [])
    for edge, nominal, invalid in [(350, 50, [39, 61]), (400, 50, [39, 61]),
                                   (950, 200, [159, 241, 599]), (1000, 50, [39, 61])]:
        for width in invalid:
            await check(f'edge {edge} width {width}', shift(s, edge, width - nominal), [])
    for gap in (599, 600, 601, 626, 627, 628, 629, 65536 + 50):
        await check(f'gap {gap}', shift(send(b, b), 5200, gap - 1000),
                    [sample]*2 if gap >= 600 else [])
    for at in (300, 320, 350, 369, 375, 399, 750, 769, 770, 930, 931):
        levels = dict(s)
        if at >= 750:
            del levels[850]
            levels[at] = 0
        else:
            levels[at] = int(at < 350)
            levels.setdefault(at + 1, 3 if at < 350 else 2)
        await check(f'DAT at {at}', sorted(levels.items()), [sample] if at in (770, 930) else [])
    # Rapid DAT changes, stable for exactly 20 clocks before the next rise.
    extra = [(t, v) for t, v in s if t != 850]
    extra.extend((i, (i % 2) * 2) for i in range(770, 931))
    await check('busy DAT', sorted(extra), [sample])
    await check('nonidle end', s[:-1]+[(4400, 2), (4450, 2)], [])


if __name__ == '__main__':
    asyncio.run(main())
