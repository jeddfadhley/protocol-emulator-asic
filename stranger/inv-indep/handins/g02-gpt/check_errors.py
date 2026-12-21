"""Directed model tests. From root use
PYTHONPATH=sw:stranger/kit python3 stranger/g02/check_errors.py
"""
import asyncio
from fractions import Fraction
import random

from pemu.bench import ModelBench
import rxcommon

import handin
import sender


def burst(data, rate=1, jitter="none"):
    return sender.edges(data, Fraction(rate), jitter, random.Random(22))


def play(*bursts, lead=1):
    samples = [0] * lead
    for times, gap in bursts:
        for i, (a, b) in enumerate(zip(times, times[1:])):
            samples.extend([int(i % 2 == 0) << 16] * (b - a))
        samples.extend([0] * gap)
    return samples


async def check(name, samples, pairs=None):
    truth = [{"earlier": a, "later": b} for a, b in (pairs or [])]
    bench = ModelBench()
    got, report = await rxcommon.run(bench, samples, 1 << 16, handin, len(truth),
                                    20 * len(truth) + 64, 5 * len(truth) + 16)
    assert not report["problems"], (name, report)
    assert got == truth, (name, got, truth)
    # The runner requires a list even when the protocol specifies error.
    error = bool(await bench.flags() & handin.ERROR)
    assert error == (pairs is None), (name, error)
    print(name, "OK", flush=True)


async def main():
    data = sender.encode(10, 6)
    example = burst(data)
    assert example == [50 * t for t in (0, 6, 8, 10, 12, 14, 18, 22, 26, 28,
                                      30, 32, 34, 38, 42, 46, 50, 52, 54, 56)]
    await check("idle", [0] * 100, [])
    await check("missing initial idle", play((example, 2000), lead=0))
    for name, malformed in [
        ("start", "11" + data[3:]),
        ("Manchester", data[:4] + "11" + data[6:]),
        ("parity", data[:-4] + "10" + data[-2:]),
        ("stop", data[:-2] + "10"),
        ("extra direction", data[:-4] + "10" + data[-4:]),
        ("illegal A/O", "1110" + "01" + "10" * 7 + "0101"),
    ]:
        await check(name, play((burst(malformed), 2000)))
    await check("missing fall", play((example, 0)))
    nominal = play((example, 2000))
    for i in (3, 43, 306, 1002, 3000):
        glitch = nominal.copy()
        glitch[i] ^= 1 << 16
        await check("one tick glitch at " + str(i), glitch)
    late = example.copy()
    late[3] += 6
    await check("incompatible edge pairs", play((late, 2000)))
    fast = burst(data, "0.98", "minus")
    slow = burst(data, "1.02", "plus")
    await check("different rates", play((fast, 2100), (slow, 2100)))
    await check("short middle gap", play((slow, 2035), (slow, 2036)))
    await check("short final gap", play((slow, 2035)))
    await check("exact minimum", play((slow, 2036)), [(10, 6)])
    await check("long gaps", play(*[(fast, g) for g in
                [3003, 3004, 3005, 3006, 65636, 67600]], lead=66000), [(10, 6)] * 6)


if __name__ == "__main__":
    asyncio.run(main())
