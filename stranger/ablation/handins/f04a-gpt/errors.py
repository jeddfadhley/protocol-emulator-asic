"""Directed rejection tests. Run with PYTHONPATH=sw:stranger/kit ."""

import asyncio

from pemu.bench import ModelBench
import rxcommon

import handin
from sender import frame, LO, HI


def samples(widths, lead=1000, trail=1000):
    signal = [0] * lead
    for i, n in enumerate(widths):
        signal += [0 if i & 1 else 65536] * n
    return signal + [0] * trail


def widths(msg, corrupt=False):
    return [50 * n for n in frame(msg, corrupt)]


def broken():
    good = widths([242])
    for i, n in enumerate(good):
        for bad in (LO[n//50 - 1] - 1, HI[n//50 - 1] + 1):
            yield f"width {i} -> {bad}", samples(good[:i]+[bad]+good[i+1:])
    for name, changes in (("bad open", {0: 100}), ("bad stuff", {3: 150}),
                          ("bad tail", {-1: 100})):
        changed = good.copy()
        for i, v in changes.items():
            changed[i] = v
        yield name, samples(changed)
    yield "CRC", samples(widths([242], True))
    yield "short idle", samples(good+[599]+good)
    yield "start high", samples(good, lead=0)
    yield "end high", samples(good, trail=0)
    yield "cut low", samples(good[:6])
    yield "zero payload", samples(widths([]))
    yield "too many bytes", samples(widths([0]*17))
    yield "partial byte", samples([200, 200]+[50]*9+[200, 200])
    for pos in (1, 23, 39, 40, 100, 198, 205, 255, 500):
        v = samples(good)
        v[1000+pos] ^= 65536
        yield f"glitch {pos}", v


async def test():
    count = 0
    for name, signal in broken():
        b = ModelBench()
        got, rep = await rxcommon.run(b, signal, 65536, handin, 1, 84, 21)
        flags = await b.flags()
        assert got == [] and flags & 0xC0 and not rep["problems"], (name, flags, got, rep)
        count += 1
    print(count, "invalid captures flagged")
    b = ModelBench()
    got, rep = await rxcommon.run(b, [0]*10000, 65536, handin, 0, 64, 16)
    assert got == [] and not (await b.flags() & 0xC0) and not rep["problems"]
    print("idle capture passed")


if __name__ == "__main__":
    asyncio.run(test())
