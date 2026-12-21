"""Stress the FIFO supply on the model. Run with PYTHONPATH=sw python3 stranger/f10b/slow.py."""
import asyncio
from pemu.bench import ModelBench
from verify import check
import handin


class SlowBench(ModelBench):
    async def write(self, addr, value):
        await self.run(239)
        await super().write(addr, value)

    async def read(self, addr, pop=True):
        value = await super().read(addr, pop)
        await self.run(237)
        return value


class Changes:
    def __init__(self):
        self.t = 0
        self.values = []

    def step(self, wires):
        if not self.values or wires != self.values[-1][1]:
            self.values.append((self.t, wires))
        self.t += 1


async def stress():
    bench = SlowBench()
    rec = bench.monitor(Changes())
    msgs = [dict(tag=0, data=[0]*n) for n in (15, 0, 14, 7, 8)]
    msgs.append(dict(tag=5, data=[200]))
    await handin.setup(bench)
    start = bench.cycles
    for msg in msgs:
        await handin.send(bench, msg)
    await bench.run(500)
    check(rec.values, start, bench.cycles, msgs)


if __name__ == '__main__':
    asyncio.run(stress())
