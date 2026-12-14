"""Additional timing check. Run from repo root with PYTHONPATH=sw:stranger/kit.

Model word data and side effects use ModelBench. Delay standalone accesses
by 220 clocks, and charge a command plus a configurable time per burst word.
This does not simulate RTL.
"""

import asyncio
import sys

from pemu.bench import ModelBench
from run_receive import SlowBench
import rxcommon

import handin
import sender


class BurstBench(SlowBench):
    def __init__(self, word_clocks):
        super().__init__(220)
        self.word_clocks = word_clocks

    async def read_burst(self, addr, n):
        await self.run(80)
        words = []
        for _ in range(n):
            await self.run(self.word_clocks - 3)
            words.append(await ModelBench.read(self, addr))
        return words


async def check(mode, word_clocks):
    items, signal = sender.make(mode, 27)
    samples = []
    for (t, value), (end, _) in zip(signal, signal[1:]):
        samples.extend([value << 16] * (end - t))
    w = sum(item["bits"] // 8 + 4 for item in items)
    expected = [item["msg"] for item in items]
    got, report = await rxcommon.run(BurstBench(word_clocks), samples, 15 << 16,
                                     handin, len(items), 4*w + 64, w + 16)
    print(mode, word_clocks, rxcommon.matched(got or [], expected), report)
    assert got == expected and not report["problems"]


if __name__ == "__main__":
    asyncio.run(check(sys.argv[1], int(sys.argv[2])))
