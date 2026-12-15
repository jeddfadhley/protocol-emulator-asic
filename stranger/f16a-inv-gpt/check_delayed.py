"""Stress the hand-in with delayed model host operations, without SPI bursts."""
import asyncio

import check
import handin
import run_tx
import txcommon
from pemu.bench import ModelBench


class SlowBench(ModelBench):
    async def write(self, addr, value):
        await self.run(219)
        await super().write(addr, value)

    async def read(self, addr, pop=True):
        await self.run(217)
        return await super().read(addr, pop)


async def main():
    msgs = [{"chan": c, "data": d} for c, d in list(check.cases())[-16:]]
    h = run_tx._Msgs([4 + 8 * len(m["data"]) for m in msgs], 16_000_000, 100_000)
    bench = SlowBench()
    trace = bench.monitor(run_tx.Recorder(bench))
    problems, log = await txcommon.run(bench, h, handin, msgs)
    assert not problems, problems
    print(bench.cycles, "clocks,", len(log), "sends")
    check.verify([{"msg": m} for m in msgs], trace.changes, txcommon.run.setup_end, bench.cycles)


if __name__ == "__main__":
    asyncio.run(main())
