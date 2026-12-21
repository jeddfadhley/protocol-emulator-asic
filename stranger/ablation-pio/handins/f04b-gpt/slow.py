"""Extra model test. From sw/ use python3 -B - < ../stranger/f04b/slow.py"""

import asyncio
import runpy
from pathlib import Path

from pemu.bench import ModelBench

folder = Path("../stranger/f04b")
firmware = runpy.run_path(str(folder / "handin.py"))
verify = runpy.run_path(str(folder / "check.py"))["verify"]


class SlowBench(ModelBench):
    """Read at the beginning and write at the end of each simulated access."""

    def __init__(self, cost):
        super().__init__()
        self.cost = cost

    async def read(self, addr, pop=True):
        value = await super().read(addr, pop)
        await self.run(self.cost - 3)
        return value

    async def write(self, addr, value):
        await self.run(self.cost - 1)
        await super().write(addr, value)


class Capture:
    def __init__(self):
        self.changes = []
        self.n = 0

    def step(self, wires):
        if not self.changes or self.changes[-1][1] != wires:
            self.changes.append((self.n, wires))
        self.n += 1


async def test(cost):
    bench = SlowBench(cost)
    capture = bench.monitor(Capture())
    await firmware["setup"](bench)
    start = bench.cycles
    messages = [{"addr": 15, "data": [x] * 15}
                for x in (255, 127, 128, 0, 254, 85, 255, 127)]
    for msg in messages:
        await firmware["send"](bench, msg)
    await bench.run(2000)
    print(f"{cost} clocks/access, {bench.cycles} clocks")
    verify(capture.changes, start, bench.cycles, messages)


for clocks in (204, 220, 240):
    asyncio.run(test(clocks))
