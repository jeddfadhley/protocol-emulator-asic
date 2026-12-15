"""Listen to PJDL mode 1 on ui_in[0] with engine 0."""

import os

from pemu import EngineConfig, assemble_file


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "receive.pasm"))
    config = EngineConfig(clkdiv=49, in_base=8, jmp_pin=8,
                          in_right=True, autopush=True, push_thresh=16)
    await bench.setup(0, program, 0, config)
    await bench.start(1)


async def receive(bench, info):
    frames = []
    frame = []
    # One read per 400 us, faster than the shortest byte even with SPI.
    # Allow the last idle check and one more polling interval after playback.
    deadline = bench.cycles + info["clocks"] + 40_000
    while len(frames) < info["messages"] and bench.cycles < deadline:
        await bench.run(20_000)
        word = await bench.pop(0)
        if word & 0x100:
            frame.append(word & 0xff)
            if word & 0x200:
                frames.append(frame)
                frame = []
    return frames
