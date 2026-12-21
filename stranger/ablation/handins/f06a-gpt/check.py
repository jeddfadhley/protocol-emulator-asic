"""Additional positive and negative checks. From the repository root run
PYTHONPATH=sw:stranger/kit python3 stranger/f06a/check.py
"""
import asyncio
import random

import rxcommon
from pemu.bench import ModelBench
import handin
from sender import bursts, transmit


async def check(name, changes, expected=None):
    samples = []
    for (t, value), (t2, _) in zip(changes, changes[1:]):
        assert t2 > t
        samples.extend([value << 16] * (t2 - t))
    expected = expected or []
    w = sum(len(m) + 4 for m in expected)
    got, report = await rxcommon.run(ModelBench(), samples, 3 << 16, handin,
                                     len(expected), 4*w + 64, w + 16)
    assert got == expected and not report['problems'], (name, got, report)
    print(name, 'OK')


def move(changes, index, shift):
    return changes[:index] + [(t + shift, v) for t, v in changes[index:]]


async def main():
    def play(*frames):
        return transmit(frames, 'min', random.Random(1))

    msg = [12, 200]
    a = bursts(msg)
    b = play(a)
    await check('idle', [(0, 0), (5000, 0)])
    await check('minimum, two messages', play(a, a), [msg, msg])
    await check('nonidle initial', [(0, 2)] + b[1:])
    await check('nonidle final', b[:-1] + [(b[-1][0]-50, 2), b[-1]])
    await check('short tail', b[:-1] + [(b[-2][0]+1, 0)], [msg])
    for n in (39, 61):
        await check(f'high {n}', move(b, 3, n - 40))
        await check(f'low {n}', move(b, 4, n - 40))
    for n in (159, 241):
        await check(f'gap {n}', move(b, 12, n - 160))
    await check('long boundary', move(play(a, a), len(b)-1, 65536), [msg, msg])
    await check('boundary 599', move(play(a, a), len(b)-1, -1))
    await check('DAT setup 19', b[:1] + [(b[1][0]+1, 2)] + b[2:])
    rise = b[2][0]
    await check('multiple legal changes',
                b[:1] + [(rise-37, 2), (rise-29, 0), (rise-20, 2)] + b[2:], [msg])
    await check('late third change',
                b[:1] + [(rise-37, 2), (rise-29, 0), (rise-19, 2)] + b[2:])
    await check('DAT hold 19', b[:12] + [(b[11][0]+19, 0)] + b[13:])
    for index, name in [(2, 'DAT during high'), (3, 'DAT in short low')]:
        t = b[index][0]+20
        v = b[index][1]
        await check(name, b[:index+1] + [(t, v ^ 2), (t+1, v)] + b[index+1:])
    await check('bad start', play([(4, 1)] + a[1:]))
    await check('bad end', play(a[:-1] + [(5, 1)]))
    await check('missing end', play(a[:-1]))
    await check('six pulses', play(a[:-1] + [(6, 0)]))
    await check('extra marker', play(a[:3] + [(5, 0)] + a[3:]))
    await check('extra symbol', play(a[:-1] + [(1, 0)] + a[-1:]))
    await check('no payload', play(bursts([])))
    await check('16 bytes', play(bursts([42]*16)))
    await check('wrong check', play(a[:-2] + [(1, 0)] + a[-1:]))
    for size in (1, 3):
        frame = bursts([0]*size)
        frame[-2] = (frame[-2][0], 1)
        await check(f'nonzero pad, size {size}', play(frame))
    await check('reject entire capture', play(a, a[:-1]))


if __name__ == '__main__':
    asyncio.run(main())
