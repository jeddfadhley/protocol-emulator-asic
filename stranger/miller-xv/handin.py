"""Listen on ui_in[0] and collect the firmware's length-tagged frames."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_DMA0_ADDR, A_RAM_ADDR, A_RAM_DATA


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "miller.pasm"))
    config = EngineConfig(in_base=8, autopush=True, push_thresh=8,
                          x=(-236) & 0xffff, crc_init=(-590) & 0xffff,
                          timeout=1200)
    await bench.setup(0, program, 0, config)
    await bench.write(A_RAM_ADDR, 0)
    await bench.dma_wide(0, 0, 0x7ff, rx=True)
    await bench.start(1)


async def receive(bench, info):
    frames = []
    words = []
    cursor = 0
    end = bench.cycles + info["clocks"]
    # Even with maximum gaps each frame takes <340k clocks including
    # its trailing gap. Skip any excess leading idle before polling.
    start = end - 340_000 * info["messages"]
    if start > bench.cycles:
        await bench.run(start - bench.cycles)

    while True:
        if bench.cycles < end:
            await bench.run(min(200_000, end - bench.cycles))
        final_snapshot = bench.cycles >= end
        head = await bench.read(A_DMA0_ADDR) & 1023
        while cursor != head:
            word = await bench.read(A_RAM_DATA)
            cursor = (cursor + 1) & 1023
            if word & 0x8000:
                # First bit received is the most significant valid bit.
                # A final word is present even for an empty remainder.
                tail = word & 7
                last = words.pop()
                bits = "".join(f"{w:08b}" for w in words)
                if tail:
                    bits += f"{last:0{tail}b}"
                frames.append(bits)
                words.clear()
            else:
                words.append(word)
        if final_snapshot:
            return frames
