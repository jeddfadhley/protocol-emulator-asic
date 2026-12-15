"""Receive 24-bit digital caliper frames on engine 0."""

import os

from pemu import EngineConfig, assemble_file


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "caliper.pasm"))
    config = EngineConfig(clkdiv=0, in_base=9, in_right=True,
                          autopush=True, push_thresh=16, timeout=899)
    await bench.setup(0, program, 0, config)
    await bench.dma(0, 0, 128, rx=True)
    await bench.start(1)


async def receive(bench, info):
    # Allow for input synchronization, final padding and the RX DMA transfer.
    await bench.run(info["clocks"] + 32)
    _, remaining = await bench.dma_state(0)
    count = 128 - remaining
    if count != 2 * info["messages"]:
        raise ValueError(f"Unexpected number of caliper words: {count}")
    words = await bench.ram_read(0, count)
    return [
        {"value": value, "negative": bool(flags & 0x10), "inch": bool(flags & 0x80)}
        for value, flags in zip(words[::2], words[1::2])
    ]
