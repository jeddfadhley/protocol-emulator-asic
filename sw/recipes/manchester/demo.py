"""Capture one Manchester-encoded word."""

import asyncio

from pemu import EngineConfig
from pemu.bench import ModelBench
from recipes import capture, setup

TX_PIN = 8
WORD = 0x34AD


async def run():
    bench = ModelBench()
    await setup(bench, __file__, EngineConfig(out_base=TX_PIN))
    await bench.push(0, WORD)
    await bench.start(1)
    return await capture(bench, 16 * 6 + 6, lambda: (bench.wires >> TX_PIN) & 1)


if __name__ == "__main__":
    print("".join(map(str, asyncio.run(run()))))
