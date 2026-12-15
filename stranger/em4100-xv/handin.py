"""Receive EM4100 frames on ui_in[0] with engine 0."""
import os

from pemu import EngineConfig, assemble_file


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "receive.pasm"))
    config = EngineConfig(
        in_base=8, jmp_pin=8, clkdiv=19, timeout=1100,
        crc_in=True, crc_poly=0x1000,
    )
    await bench.setup(0, program, 0, config)
    await bench.dma(0, 0, 127, rx=True)
    await bench.start(1)


async def receive(bench, info):
    await bench.run(info["clocks"])
    count, _ = await bench.dma_state(0)
    words = await bench.ram_read(0, count)
    return [
        {"customer": words[i], "data": (words[i + 1] << 16) | words[i + 2]}
        for i in range(0, count, 3)
    ]
