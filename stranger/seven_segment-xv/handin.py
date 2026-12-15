"""Collect one complete display pattern per RX DMA word."""

import os

from pemu import EngineConfig, assemble_file


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "display.pasm"))
    config = EngineConfig(clkdiv=0, in_base=8, out_right=True, in_right=False, y=0)
    await bench.setup(0, program, 0, config)
    await bench.dma(0, 0, 32, rx=True)
    await bench.start(1)


async def receive(bench, info):
    await bench.run(info["clocks"])
    # DMA starts at zero and cannot wrap in 32 transfers.
    end, _ = await bench.dma_state(0)
    return await bench.ram_read(0, end)
