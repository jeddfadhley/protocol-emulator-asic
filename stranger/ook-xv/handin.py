"""Oregon Scientific v3 receiver. DMA records one word per nibble and a terminator."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_DMA0_ADDR


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "ook.pasm"))
    config = EngineConfig(in_base=8, clkdiv=999, timeout=40,
                          in_right=True, autopush=True, push_thresh=16)
    await bench.setup(0, program, 0, config)
    await bench.dma_wide(0, 0, 1024, rx=True)
    await bench.start(1)


async def receive(bench, info):
    # The trailing gap includes the timeout and the final DMA transfer.
    await bench.run(info["clocks"])
    count = (await bench.read(A_DMA0_ADDR)) & 0x3ff
    words = await bench.ram_read(0, count)

    messages = []
    fields = []
    for word in words:
        if word != 0xffff:
            fields.append(word)
            continue
        a, b, c, d, channel, hi, lo, flags = fields[:8]
        messages.append({
            "id": (a << 12) | (b << 8) | (c << 4) | d,
            "channel": channel,
            "rolling": (hi << 4) | lo,
            "flags": flags,
            "data": fields[8:-2],  # omit the two checksum nibbles
        })
        fields = []
    return messages
