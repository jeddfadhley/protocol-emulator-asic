"""Run with PYTHONPATH=sw:stranger/kit python3 stranger/f04a/checks.py."""

import asyncio
from itertools import cycle
from random import Random

import rxcommon
from pemu.bench import ModelBench
from pemu.model import A_DMA1_ADDR
from run_receive import SlowBench

import handin
from sender import DATA, WINDOWS, capture, crc8, frame


async def check(name, runs, expected, *, high=False, slow=False, invalid=False):
    samples = []
    for i, n in enumerate(runs):
        samples.extend([DATA if (i % 2) ^ high else 0] * n)
    bench = SlowBench(220) if slow else ModelBench()
    w = sum(len(msg) + 4 for msg in expected)
    got, report = await rxcommon.run(bench, samples, DATA, handin, len(expected),
                                     4 * w + 64, w + 16)
    assert not report["problems"], (name, report)
    assert got == expected, (name, got, expected)
    flags = await bench.flags()
    assert bool(flags & 128) == invalid, (name, flags)
    print(name, "OK", report["reads"], "reads", report["writes"], "writes", flush=True)
    return bench


def nominal(payload, corrupt=False):
    return [u * 50 for u in frame(payload, corrupt)]


async def valid():
    assert crc8([242]) == 0x86 and crc8([1, 2, 3]) == 0x82
    assert frame([242]) == [4, 4, 4, 1, 4, 1, 1, 3, 3, 1, 2, 3, 4, 4, 1]
    await check("idle", [100], [])
    await check("single-sample end idles", [1, *nominal([242]), 1], [[242]])
    messages = [list(range(base, base + 16)) for base in range(0, 256, 16)]
    widths = [cycle(range(lo, hi + 1)) for lo, hi in WINDOWS]
    runs = [1000]
    for msg in messages:
        runs.extend(next(widths[u - 1]) for u in frame(msg))
        runs.append(600)
    assert all(set(range(lo, hi + 1)) <= set(runs) for lo, hi in WINDOWS)
    await check("all bytes and widths", runs, messages, slow=True)
    rng = Random(1701)
    messages = [[rng.randrange(256) for _ in range(n)] for n in range(1, 17)]
    runs = capture(messages, "mixed", rng)
    runs[len(frame(messages[0])) + 1] = 65536 + 600
    await check("lengths 1..16 and long idle", runs, messages)


async def malformed():
    example = nominal([242])
    for i, (lo, hi) in enumerate(WINDOWS):
        pos = example.index(50 * (i + 1))
        for n in (lo - 1, hi + 1):
            altered = example.copy()
            altered[pos] = n
            await check(f"width {n}", [100, *altered, 600], [], invalid=True)
    for gap in (43, 187, 595, 596, 597, 598, 599):
        await check(f"gap {gap}", [1, *example, gap, *example, 1], [], invalid=True)
    cases = {
        "bad CRC": nominal([242], True),
        "bad opening": [150, *example[1:]],
        "bad stuff": [*example[:3], 100, *example[4:]],
        "bad tail": [*example[:-1], 100],
        "partial byte": [200, 200] + [50] * 9 + [200, 200],
        "empty body": [200] * 4 + [50],
        "check only": nominal([]),
        "over length": nominal([0] * 17),
        "missing closing flag": example[:-4],
        "short glitch inside long run": [20, 1, 179, *example[1:]],
        "very long high": [65536 + 200, *example[1:]],
    }
    for name, signal in cases.items():
        await check(name, [1, *signal, 1], [], invalid=True)
    await check("starts high", [*example, 1], [], high=True, invalid=True)
    await check("ends high", [1, *example], [], invalid=True)
    await check("ends at first rise", [1, 1], [], invalid=True)


async def recovery():
    # Inspect DMA separately after the run. Even though the capture is
    # rejected, the next frame after a qualifying idle should be parsed.
    for n in (1, 39, 40, 42, 43, 214, 593, 594, 595, 596, 597, 598, 599, 1000):
        runs = [1, n, 600, *nominal([37]), 1]
        bench = await check(f"recover after high {n}", runs, [], invalid=True)
        count = (await bench.read(A_DMA1_ADDR)) & 1023
        assert await bench.ram_read(0, count) == [37, 0xFFFF], n


async def main():
    await valid()
    await malformed()
    await recovery()


if __name__ == "__main__":
    asyncio.run(main())
