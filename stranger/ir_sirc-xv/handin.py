"""Receive Sony SIRC on ui_in[0] with Chronium engine 0."""

import os

from pemu import EngineConfig, assemble_file


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "sirc.pasm"))
    cfg = EngineConfig(in_base=8, in_right=True, clkdiv=1499, timeout=49)
    await bench.setup(0, program, 0, cfg)
    await bench.start(1)


async def receive(bench, info):
    messages = []
    # Poll every 10 ms. Allow one extra interval for the final gap timeout.
    interval = 500_000
    for _ in range(info["clocks"] // interval + 2):
        if len(messages) == info["messages"]:
            break
        await bench.run(interval)
        level = ((await bench.status(0)) >> 8) & 7
        for _ in range(level // 2):
            payload = await bench.pop(0)
            header = await bench.pop(0)
            bits = header >> 7
            msg = {"bits": bits, "command": header & 0x7F,
                   "address": payload & (0xFF if bits == 15 else 0x1F)}
            if bits == 20:
                msg["extended"] = payload >> 5
            messages.append(msg)
    return messages
