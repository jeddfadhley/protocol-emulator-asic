"""DSI monitor on ui_in[0]."""

import os

from pemu import EngineConfig, assemble_file


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "dsi.pasm"))
    config = EngineConfig(in_base=8, clkdiv=1999, autopush=True, push_thresh=8)
    await bench.setup(0, program, 0, config)
    await bench.dma(0, 0, 255, rx=True)  # continuous RX into RAM words 0..127
    await bench.start(1)


async def receive(bench, info):
    await bench.run(info["clocks"])
    # One complete byte per word. Nine frames fit without wrapping.
    end, _ = await bench.dma_state(0)
    return await bench.ram_read(0, end)
