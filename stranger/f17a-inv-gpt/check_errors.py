"""PYTHONPATH=sw:stranger/kit python3 stranger/f17a/check_errors.py"""
import asyncio
import random

from pemu.bench import ModelBench
import rxcommon
from run_receive import SlowBench

import generate
import handin


def test_runs(msg):
    return list(generate.runs([msg], "fast", random.Random(17)))


def cases():
    base = test_runs([27])
    yield "idle", [1000], []
    yield "initial high", [0] + base[1:], []
    yield "one good", base, [[27]]
    for n in (40, 999, 1000, 1001):
        yield f"last low {n}", base[:-1] + [n], [[27]] if n >= 1000 else []
    for i in (1, 2, 3):
        for n in (1, 38, 39, 1000, 1500):
            yield f"run {i} width {n}", base[:i] + [n] + base[i+1:], []
        for n in (1, 38, 39):
            yield f"glitch {i} at {n}", base[:i] + [n, 1, base[i]-n-1] + base[i+1:], []
    for i, window in enumerate(generate.LIMITS):
        for j, (low, high) in enumerate(window):
            if high == 40 and j == 0:
                low *= 2
                high *= 2
            pair = [low, high + 2*j - 1]
            yield f"outside {i} limit {j}", base[:2+2*i] + pair + base[4+2*i:], []
    yield "high held", base[:-1], []
    yield "short header only", [1, 100], []
    yield "no cells", [1, 100, 1500], []
    yield "CHECK alone", base[:10] + [1500], []
    yield "partial byte", base[:-3] + [1500], []
    yield "overlength", test_runs([0] * 17), []
    # Change a CHECK cell to a different legal value.
    wrong = base[:-3] + [50, 150, 1250]
    yield "wrong check", wrong, []
    yield "bad second invalidates all", base + wrong[1:], []
    # The last pair is timestamped at +49. The next wait starts
    # at +52 and times out at +3252. Header strobes arrive at rise+6.
    for gap in (3245, 3246, 3247):
        yield f"timeout race {gap}", base[:-1] + [gap] + base[1:], [[27], [27]]
    yield "distant second", base[:-1] + [67000] + base[1:], [[27], [27]]


async def main():
    for i, (name, lengths, expected) in enumerate(cases(), 1):
        signal = []
        for k, n in enumerate(lengths):
            signal.extend([(k & 1) << 16] * n)
        bench = SlowBench(220) if name == "last low 999" else ModelBench()
        got, report = await rxcommon.run(bench, signal, 1 << 16, handin,
                                         len(expected), 104, 26)
        assert got == expected and not report["problems"], (name, got, report)
    print(i, "cases passed")


if __name__ == "__main__":
    asyncio.run(main())
