"""Listen for J1850 VPW frames on ui_in[0] using engine 0."""

import os

from pemu import EngineConfig, assemble_file


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "vpw.pasm"))
    config = EngineConfig(
        in_base=8,
        clkdiv=49,             # 1 us per tick at 50 MHz
        y=96 - 7,              # width threshold minus timestamp offset
        timeout=240 - 8,       # wait first evaluates 8 ticks after the edge
        autopush=True,
        push_thresh=8,
    )
    await bench.setup(0, program, 0, config)
    await bench.start(1)


async def receive(bench, info):
    messages = []
    frame = []
    while len(messages) < info["messages"]:
        # 600 us between drains. Even the closest pair of words (CRC
        # and EOF) is separated by 11,850 clocks.
        await bench.run(30_000)
        available = (await bench.status(0) >> 8) & 7
        for _ in range(available):
            word = await bench.pop(0)
            if word == 0xFFFF:
                messages.append({"header": frame[:3], "data": frame[3:-1]})
                frame = []
            else:
                frame.append(word)
    return messages
