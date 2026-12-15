"""Receive XY2-100 X positions on engine 0."""

import os

from pemu import EngineConfig, assemble_file


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "receiver.pasm"))
    config = EngineConfig(clkdiv=0, in_base=10, jmp_pin=9)
    await bench.setup(0, program, 0, config)
    await bench.dma(0, 0, 32, rx=True)  # Room for the entire 12–16 frame burst.
    await bench.start(1)


async def receive(bench, info):
    await bench.run(info["clocks"])
    # DMA started at zero, so its next address counts the words received.
    count, _ = await bench.dma_state(0)
    return await bench.ram_read(0, count)
