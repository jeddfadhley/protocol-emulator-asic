"""PYTHONPATH=sw python3 -B stranger/f09b/check_slow.py

Stress the host handshakes with 220 clocks per register access on the model.
This does not simulate the SPI interface.
"""

import asyncio

from pemu.bench import ModelBench

import handin
from check import cases, check


class SlowBench(ModelBench):
    async def write(self, addr, value):
        await self.run(219)
        await super().write(addr, value)

    async def read(self, addr, pop=True):
        await self.run(80)
        value = await super().read(addr, pop)
        await self.run(137)
        return value


class Recorder:
    def __init__(self, bench):
        self.bench = bench
        self.changes = []

    def step(self, pins):
        assert self.bench.core.pin_oe & 1
        if not self.changes or pins != self.changes[-1][1]:
            self.changes.append((self.bench.cycles, pins))


async def main():
    bench = SlowBench()
    await handin.setup(bench)
    start = bench.cycles
    recorder = bench.monitor(Recorder(bench))
    messages = next(cases())
    for msg in messages:
        await handin.send(bench, msg)
    await bench.run(100_000)
    check(recorder.changes, start, bench.cycles, messages)
    print(bench.cycles, "clocks")


if __name__ == "__main__":
    asyncio.run(main())
