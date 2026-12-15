"""Collect EV1527 words from Chronium engine 0."""

import os

from pemu import EngineConfig, assemble_file


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "rc_encode.pasm"))
    config = EngineConfig(clkdiv=999, in_base=8, in_right=True,
                          autopush=True, push_thresh=16)
    await bench.setup(0, program, 0, config)
    await bench.start(1)


async def receive(bench, info):
    end = bench.cycles + info["clocks"]
    messages = []
    while bench.cycles < end:
        # One code word takes at least 1.92 million clocks. The four
        # FIFO slots hold two complete words, even with slow SPI reads.
        await bench.run(min(1_000_000, end - bench.cycles))
        level = (await bench.status(0) >> 8) & 7
        for _ in range(level // 2):
            low = await bench.pop(0)
            high = await bench.pop(0)
            messages.append({"address": low | ((high & 15) << 16),
                             "data": (high >> 4) & 15})
    return messages
