"""Additional model checks. Run from root with
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=sw:stranger/kit python3 stranger/f13a/checks.py
Add 'blocks' to test the decoding engine on all 5**6 inputs in isolation.
Add 'sweep' to sweep one symbol, START and an inter-frame gap from 1 to 301.
"""
import asyncio
import itertools
import sys

from pemu.bench import ModelBench
from pemu.host import ctrl
from pemu.model import A_CTRL, A_CTRL2, A_DMA1_COUNT
import rxcommon
from run_receive import SlowBench

import handin
from sender import corrupt, encode


def runs(value, fault=0):
    return [40 + 30*d for d in corrupt(encode(value), fault)]


async def signals(sweep=False):
    count = 0

    async def check(widths, want=None, slow=False, first=1):
        nonlocal count
        bench = SlowBench(220) if slow else ModelBench()
        samples = []
        for i, n in enumerate(widths):
            samples.extend([((first ^ i) & 1) << 16] * n)
        got, rep = await rxcommon.run(bench, samples, 1 << 16, handin,
                                      len(want or []), 64, 16)
        assert not rep["problems"], rep
        assert got == ([None] if want is None else want), (widths, got, want)
        count += 1

    data = runs(167)
    frame = [1, 250] + runs(1) + data
    if sweep:
        for t in range(1, 302):
            # Replace just one digit of zero. Any valid symbol must
            # correct back to zero, including an extreme change of 0 to 4.
            valid = any(abs(t - (40 + 30*s)) <= 14 for s in range(5))
            await check(frame[:8] + [t] + [40]*5 + [300], [[0]] if valid else None)
            await check([1, t] + frame[2:] + [300],
                        [[167]] if 220 <= t <= 280 else None)
            await check(frame + [t] + frame[1:] + [300],
                        [[167], [167]] if t >= 300 else None)
        print(count, "width checks passed")
        return
    await check([1], [])
    await check([700], [], slow=True)
    await check([5, 500], first=0)
    for t in (1, 25, 219, 220, 280, 281, 284, 285, 300):
        await check([5, t] + frame[2:] + [1000], [[167]] if 220 <= t <= 280 else None)
    for t in (1, 10, 25, 55, 85, 115, 145, 175, 219, 250, 289, 290, 310):
        for i in (2, 9, 13):  # header, payload, last
            bad = frame.copy()
            bad[i] = t
            await check(bad + [1100])
    for t in (174, 175, 289, 290, 294, 298, 299, 300, 301):
        await check(frame + [t] + frame[1:] + [1000],
                    [[167], [167]] if t >= 300 else None)
    for slow in (False, True):
        for t in (299, 300):
            await check(frame + [t], [[167]] if t == 300 else None, slow)
    for n in (0, 17, 255, 624):
        await check([5, 250] + runs(n) + data + [1100])
    for v in (256, 624):
        await check(frame[:8] + runs(v) + [1100])
    for cut in range(2, len(frame)+1):
        await check(frame[:cut])
    await check(frame + data + [1100])
    await check(frame + [2000, 1])
    # Insert a one-clock glitch into each level during classification.
    for i in (2, 3):
        for t in (1, 5, 23, 24, 25):
            await check(frame[:i] + [t, 1, frame[i]-t-1] + frame[i+1:] + [1100])
    for k in range(25):
        await check([1, 250] + runs(1, k) + runs(167, k) + [1000], [[167]])
    print(count, "signal checks passed")


async def all_blocks():
    # Each legal codeword of length six has 25 neighbours counting itself.
    # These disjoint sets cover all inputs. Run blocks.pasm on each, with a
    # known header, then check the returned word or the firmware error flag.
    bench = ModelBench()
    await handin.setup(bench)
    await bench.write(A_CTRL2, 0)
    await bench.write(A_CTRL, ctrl(enable=2))
    seen = set()
    for value, fault in itertools.product(range(625), range(25)):
        row = corrupt(encode(value), fault)
        seen.add(tuple(row))
        await bench.write(A_CTRL, ctrl(enable=2, restart=2))
        await bench.flag_clr(255)
        await bench.write(0x58, 0)  # reset ring pointer
        await bench.write(0x78, 2)  # extended bank
        await bench.write(0x58, 1)  # one payload block left
        await bench.write(0x78, 0)
        await bench.dma_wide(1, 512, 1, rx=True)
        await bench.ram_write(0, row)
        await bench.flag_set(1)
        await bench.run(145)
        flags = await bench.flags()
        if value > 255:
            assert flags & 128, (value, fault, flags)
        else:
            assert flags == 2, (value, fault, flags)
            assert await bench.read(A_DMA1_COUNT) == 0
            assert await bench.ram_read(512, 1) == [value], (value, fault)
        assert await bench.ram_read(0, 6) == encode(value), (row, value, fault)
    assert len(seen) == 5**6
    print(len(seen), "block inputs passed")


if __name__ == "__main__":
    asyncio.run(all_blocks() if "blocks" in sys.argv else signals("sweep" in sys.argv))
