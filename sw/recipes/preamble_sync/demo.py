"""Capture a preamble byte, sync byte and one payload byte."""

import asyncio

from pemu import EngineConfig
from pemu.bench import ModelBench
from recipes import capture, setup

TX_PIN = 8
PREAMBLE, SYNC, PAYLOAD = 0xAA, 0xD5, 0xC3


async def run():
    bench = ModelBench()
    await setup(bench, __file__, EngineConfig(
        out_base=TX_PIN, set_base=TX_PIN, set_count=1, autopull=True, x=23,
    ))
    await bench.push(0, PREAMBLE << 8 | SYNC)
    await bench.push(0, PAYLOAD << 8)
    await bench.start(1)
    await bench.flag_set(1)
    return await capture(bench, 102, lambda: (bench.wires >> TX_PIN) & 1)


if __name__ == "__main__":
    print("".join(map(str, asyncio.run(run()))))
