"""Passive Microwire receiver on engine 0."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_DMA0_ADDR

HERE = os.path.dirname(os.path.abspath(__file__))
RING_MASK = 1023


async def setup(bench):
    program = assemble_file(os.path.join(HERE, "microwire.pasm"))
    await bench.setup(0, program, 0, EngineConfig(in_base=10, jmp_pin=8))
    await bench.dma_wide(0, 0, 0x7FF, rx=True)
    await bench.start(1)


async def receive(bench, info):
    # Allow the last CS fall to reach the engine and the final push to reach RAM.
    end = bench.cycles + info["clocks"] + 16
    pos = 0
    count = 0
    messages = []
    parts = []
    while True:
        # Sleep between small batches, but keep draining during a fast burst.
        if count < 64 and bench.cycles < end:
            await bench.run(min(100_000, end - bench.cycles))
        final = bench.cycles >= end
        head = await bench.read(A_DMA0_ADDR) & RING_MASK
        count = (head - pos) & RING_MASK
        if count:
            for word in await bench.ram_read(pos, count):
                # The high set bit is the firmware's prefix. A full chunk
                # has it in bit 15, and every frame ends with a short chunk.
                parts.append(format(word, "b")[1:])
                if not word & 0x8000:
                    messages.append("".join(parts))
                    parts.clear()
            pos = head
        if final:
            return messages
