"""Feed a start bit and one NRZ byte to the receive line decoder."""

import asyncio

from pemu import EngineConfig
from pemu.bench import ModelBench
from pemu.host import ext_writes
from recipes import setup

RX_PIN = 9  # ui_in[1]
PAD_MASK = 1 << (RX_PIN - 8)
CLOCKS_PER_BIT = 16
BYTE = 0xA6


async def run():
    bench = ModelBench()
    bench.ui_drive = PAD_MASK
    await setup(bench, __file__, EngineConfig(in_base=12, autopush=True, push_thresh=8))
    await bench.apply(ext_writes(0, {1: 4096, 2: 0x80, 0: RX_PIN}))
    await bench.apply(ext_writes(0, {0: RX_PIN | 0x10}))
    await bench.start(1)
    await bench.run(32)  # idle high before the low start bit
    for bit in [0] + [(BYTE >> i) & 1 for i in range(7, -1, -1)]:
        bench.ui_drive = PAD_MASK if bit else 0
        await bench.run(CLOCKS_PER_BIT)
    bench.ui_drive = PAD_MASK
    await bench.run(3 * CLOCKS_PER_BIT)
    level = ((await bench.status(0)) >> 8) & 7
    return [await bench.pop(0) for _ in range(level)]


if __name__ == "__main__":
    print(asyncio.run(run()))
