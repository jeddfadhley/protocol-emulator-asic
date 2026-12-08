"""Send six words with DMA and capture the TX pin once per clock."""

import asyncio

from pemu import EngineConfig
from pemu.bench import ModelBench
from recipes import capture, setup

TX_PIN = 8
RAM_START = 200
FRAME = (0xA53C, 0x5678, 0x9ABC, 0xDEF0, 0x1357, 0x2469)


async def run():
    bench = ModelBench()
    bits = 16 * len(FRAME)
    await setup(bench, __file__, EngineConfig(out_base=TX_PIN, autopull=True, x=bits - 1))
    await bench.ram_write(RAM_START, FRAME)
    await bench.dma_wide(0, RAM_START, len(FRAME))
    await bench.run(5)  # allow four words to reach the FIFO before enabling TX
    await bench.start(1)
    samples = await capture(bench, 2 * bits + 4, lambda: (bench.wires >> TX_PIN) & 1)
    return samples, await bench.flags()


if __name__ == "__main__":
    print(asyncio.run(run()))
