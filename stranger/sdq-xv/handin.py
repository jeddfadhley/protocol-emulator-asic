"""Collect SDQ bytes and message boundaries from Chronium engine 0."""

import os

from pemu import EngineConfig, assemble_file


HERE = os.path.dirname(os.path.abspath(__file__))
END_MESSAGE = 0xFFFF
POLL_CLOCKS = 4096


async def setup(bench):
    program = assemble_file(os.path.join(HERE, "sdq.pasm"))
    cfg = EngineConfig(clkdiv=7, in_base=8, jmp_pin=8, timeout=72,
                       in_right=True, autopush=True, push_thresh=8)
    await bench.setup(0, program, 0, cfg)
    await bench.start(1)


async def receive(bench, info):
    messages = []
    current = []
    # Allow for the final idle timeout even if playback ends at the last cell.
    deadline = bench.cycles + info["clocks"] + POLL_CLOCKS
    while len(messages) < info["messages"]:
        if bench.cycles >= deadline:
            raise TimeoutError("Missing SDQ end marker")
        await bench.run(POLL_CLOCKS)
        level = (await bench.status(0) >> 8) & 7
        for _ in range(level):
            word = await bench.pop(0)
            if word == END_MESSAGE:
                messages.append(current)
                current = []
            else:
                current.append(word >> 8)
    return messages
