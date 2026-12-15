"""Listen on ui_in[0] and collect SWIM fields from engine 0's RX DMA ring."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_DMA0_ADDR, A_RAM_ADDR, A_RAM_DATA


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "swim.pasm"))
    await bench.setup(0, program, 0, EngineConfig(in_base=8))
    await bench.write(A_RAM_ADDR, 0)
    await bench.dma_wide(0, 0, 0x7FF, rx=True)
    await bench.start(1)


async def receive(bench, info):
    # Both RAM pointers advance modulo 1024. Drain only as far as each
    # snapshot of the DMA pointer, even if more frames arrive during SPI.
    words = []
    remaining = info["clocks"] + 2048  # allow for lead-in and input latency
    while remaining:
        interval = min(remaining, 256_000)
        await bench.run(interval)
        remaining -= interval
        end = await bench.read(A_DMA0_ADDR) & 0x3FF
        for _ in range((end - len(words)) & 0x3FF):
            words.append(await bench.read(A_RAM_DATA))

    messages = []
    fields = iter(words)
    for code in fields:
        message = {"cmd": ("SRST", "ROTF", "WOTF")[code]}
        if code:
            count = next(fields)
            message["addr"] = (next(fields) << 16) | (next(fields) << 8) | next(fields)
            message["data"] = [next(fields) for _ in range(count)]
        messages.append(message)
    return messages
