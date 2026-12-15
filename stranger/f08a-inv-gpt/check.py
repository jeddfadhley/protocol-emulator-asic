"""Extra boundary tests. From root, PYTHONPATH=sw:stranger/kit python3 stranger/f08a/check.py"""
import asyncio
from random import Random

import rxcommon
from pemu.hostapi import HostApi
from pemu.bench import ModelBench
from run_receive import SlowBench

import handin
from sender import masks, signal


def samples(changes):
    return [v for (a, v), (b, _) in zip(changes, changes[1:]) for _ in range(b-a)]


def craft(seq):
    level = 0
    data = [level] * 10
    for m in seq:
        level ^= m << 16
        data.extend([level] * 50)
    return data + [level] * 200


class SerialTiming(HostApi):
    """220-clock transactions with trailing delay after a core write."""
    def __init__(self):
        self.bus = ModelBench()

    def __getattr__(self, name):
        return getattr(self.bus, name)

    async def write(self, addr, value):
        await self.bus.run(192)
        await self.bus.write(addr, value)
        await self.bus.run(27)

    async def read(self, addr, pop=True):
        await self.bus.run(64)
        value = await self.bus.read(addr, pop)
        await self.bus.run(153)
        return value


class Toggle:
    def __init__(self, period):
        self.tick = 0
        self.period = period

    def step(self, wires):
        self.tick += 1
        return self.tick // self.period & 1


async def run(name, data, messages, valid=True, pad=0):
    w = sum((12 * len(m) + 7) // 8 + 4 for m in messages)
    bench = SerialTiming() if pad == "serial" else SlowBench(pad)
    for k in range(4, 8):
        bench.ui(Toggle(k - 3), k)
    got, rep = await rxcommon.run(bench, data, 15 << 16, handin,
                                  len(messages), 4 * w + 64, w + 16)
    problems = rep['problems']
    if valid:
        assert got == messages and not problems, (name, got, rep)
    else:
        assert len(problems) == 1 and "ValueError('OTQ-4" in problems[0], (name, got, rep)
    print(name, 'accepted' if valid else problems[0], flush=True)


async def main():
    rng = Random(983)
    msg = [[1234, 7]]
    assert list(masks(msg[0])) == [2, 11, 2, 2, 8, 8, 8, 7, 7, 2, 13, 14]
    await run('idle', [0] * 300, [])
    for tail in (249, 250):
        for pad in (0, 220):
            await run(f'tail={tail} pad={pad}', samples(signal(msg, rng, tail=tail)),
                      msg, tail == 250, pad)
    await run('serial write lag', samples(signal(msg, rng, tail=250)), msg, pad='serial')
    for gap in (249, 250):
        await run(f'gap={gap}', samples(signal(msg * 2, rng, gap=gap, spread=0)),
                  msg * 2, gap == 250)
    for d in (41, 42, 58, 59):
        await run(f'interval={d}', samples(signal(msg, rng, spacing=d, spread=0)),
                  msg, 42 <= d <= 58)
    for spread in (12, 13):
        await run(f'spread={spread}', samples(signal(msg, rng, spread=spread)),
                  msg, spread == 12)
    v = list(masks(msg[0]))
    await run('two wires', craft([3, 10] + v[2:]), msg, False)
    await run('four wires', craft([15, 6] + v[2:]), msg, False)
    await run('check', craft(v[:-2] + [1, 2]), msg, False)
    await run('closing level', craft(v[:-1] + [1]), msg, False)
    await run('short', craft([8] * 4), msg, False)
    await run('long', craft(list(masks([2] * 11))), msg, False)
    await run('partial', craft([8] * 10), msg, False)
    first = craft(v)
    first[0] = 1 << 16
    await run('nonzero first', first, msg, False)
    checks = [[654], [655], [47]]  # residues 0, 1, 508
    await run('check extremes', samples(signal(checks, rng)), checks)
    for spread in range(13):
        d = 42 + spread
        await run(f'd={d} skew={spread}', samples(signal(msg, rng, spacing=d,
                  spread=spread, start=1)), msg)
    for d in range(55, 58):
        await run(f'd={d}', samples(signal(msg, rng, spacing=d, spread=1)), msg)
    # Cross the TIME wrap within a message, then separate frames by > 2^16.
    await run('wrap', samples(signal(msg * 2, rng, start=63100, gap=65586)),
              msg * 2)


if __name__ == '__main__':
    asyncio.run(main())
