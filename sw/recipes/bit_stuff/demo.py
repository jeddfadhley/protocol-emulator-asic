"""Capture the data and side-set clock for one stuffed word."""

import asyncio

from pemu import EngineConfig
from pemu.bench import ModelBench
from pemu.model import A_PIN_SET
from recipes import capture, setup

DATA_PIN = 8
CLOCK_PIN = 9
WORD = 0b1111111111011111


async def run(word=WORD):
    bench = ModelBench()
    await setup(bench, __file__, EngineConfig(
        out_base=DATA_PIN, set_base=DATA_PIN, set_count=1, side_base=CLOCK_PIN,
    ))
    await bench.write(A_PIN_SET, 1 << CLOCK_PIN)
    await bench.push(0, word)
    await bench.start(1)
    return await capture(bench, 240, lambda: ((bench.wires >> CLOCK_PIN) & 1,
                                              (bench.wires >> DATA_PIN) & 1))


if __name__ == "__main__":
    print(asyncio.run(run()))
