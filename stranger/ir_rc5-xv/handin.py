"""Extended RC-5 receiver on engine 0, with one DMA word per frame."""

import os

from pemu import EngineConfig, assemble_file


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "rc5.pasm"))
    # ui_in[0] is logical pin 8. At 50 MHz, 2,000 clocks give a 40 us tick.
    config = EngineConfig(in_base=8, clkdiv=1999, autopush=True, push_thresh=13)
    await bench.setup(0, program, 0, config)
    await bench.dma(0, 0, 255, rx=True)  # continuous capture into RAM[0:128]
    await bench.start(1)


async def receive(bench, info):
    # Allow for synchronization, sampling, autopush and the DMA transfer.
    await bench.run(info["clocks"] + 10_000)
    count, _ = await bench.dma_state(0)
    words = await bench.ram_read(0, count)
    return [
        {"address": (word >> 7) & 31, "command": word & 127, "toggle": (word >> 12) & 1}
        for word in words
    ]
