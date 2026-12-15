"""LFAST RX on engine 0, with the complete capture buffered in packet RAM."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_DMA0_ADDR


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "rx.pasm"))
    sync = 0xA84B
    # MOV PC uses the last three sync bits and the first three header bits.
    assert program.labels["sizes"] == (sync & 7) << 3
    config = EngineConfig(clkdiv=0, in_base=8, crc_init=sync)
    await bench.setup(0, program, 0, config)
    await bench.dma_wide(0, 0, 1024, rx=True)
    await bench.start(1)


async def receive(bench, info):
    # Even 14 maximum frames use only 910 words. The final idle interval
    # leaves ample time for the last PUSH and DMA transfer before this read.
    await bench.run(info["clocks"])
    count = (await bench.read(A_DMA0_ADDR)) & 0x3FF
    words = iter(await bench.ram_read(0, count))
    messages = []
    for header in words:
        length = header >> 5
        messages.append({
            "channel": (header >> 1) & 15,
            "cts": header & 1,
            "payload": [next(words) for _ in range(length)],
        })
    return messages
