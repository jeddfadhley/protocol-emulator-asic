"""Listen for SLE 4432/4442 commands on Chronium engine 0."""

import os

from pemu import EngineConfig, assemble_file


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "receive.pasm"))
    config = EngineConfig(in_base=10, jmp_pin=9, in_right=True,
                          autopush=True, push_thresh=16)
    await bench.setup(0, program, 0, config)
    # Short DMA window, with room for 63 commands without wrapping.
    await bench.dma(0, 0, 126, rx=True)
    await bench.start(1)


async def receive(bench, info):
    await bench.run(info["clocks"])
    count, _ = await bench.dma_state(0)  # next RAM address, starting at 0
    words = await bench.ram_read(0, count)
    return [
        {"control": pair & 0xff, "address": pair >> 8, "data": data}
        for pair, data in zip(words[::2], words[1::2])
    ]
