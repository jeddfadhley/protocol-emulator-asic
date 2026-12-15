"""Listen on ui_in[0] with engine 0 and capture complete frames in packet RAM."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_DMA0_COUNT

_HERE = os.path.dirname(os.path.abspath(__file__))
_RAM_WORDS = 1024


async def setup(bench):
    program = assemble_file(os.path.join(_HERE, "rx.pasm"))
    cfg = EngineConfig(clkdiv=0, timeout=799, autopush=True, push_thresh=16)
    await bench.setup(0, program, 0, cfg)
    await bench.dma_wide(0, 0, _RAM_WORDS, rx=True)
    await bench.start(1)


async def receive(bench, info):
    await bench.run(info["clocks"])
    remaining = await bench.read(A_DMA0_COUNT)
    words = await bench.ram_read(0, _RAM_WORDS - remaining)

    # Lengths follow their payloads, so unpack from the end of RAM.
    frames = []
    while words:
        length = words.pop()
        full, tail = divmod(length, 16)
        last = words.pop()
        parts = [f"{words.pop():016b}" for _ in range(full)]
        frames.append("".join(reversed(parts)) + f"{last:0{tail}b}")
    return frames[::-1]
