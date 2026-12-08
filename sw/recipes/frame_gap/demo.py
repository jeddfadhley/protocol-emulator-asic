"""Capture two four-tick frames separated by a sixteen-tick idle gap."""

import asyncio

from pemu import EngineConfig
from pemu.bench import ModelBench
from recipes import capture, setup

TX_PIN = 8


async def run():
    bench = ModelBench()
    await setup(bench, __file__, EngineConfig(clkdiv=2, set_base=TX_PIN, set_count=1))
    await bench.start(1)
    await bench.flag_set(1)
    return await capture(bench, 80, lambda: (bench.wires >> TX_PIN) & 1)


if __name__ == "__main__":
    print("".join(map(str, asyncio.run(run()))))
