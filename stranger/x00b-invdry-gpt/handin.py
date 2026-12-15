"""Receive TICKTOCK on ui_in[0]. All three engines run at 50 MHz."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_DMA1_ADDR

HERE = os.path.dirname(os.path.abspath(__file__))
BUSY = 1 << 5
BAD = 1 << 6


async def setup(bench):
    # Engine 0 uses the two CRC halves as constant registers.
    programs = [
        ("runs", EngineConfig(in_base=8, timeout=300, y=-220 & 0xffff,
                              crc_init=-68 & 0xffff, crc_init_x=-108 & 0xffff)),
        ("frame", EngineConfig(in_base=8, timeout=898, out_right=True,
                               crc_in=True, crc_poly=0x9b00)),
        ("guard", EngineConfig(in_base=8, jmp_pin=8, timeout=26)),
    ]
    for engine, (name, cfg) in enumerate(programs):
        program = assemble_file(os.path.join(HERE, name + ".pasm"))
        await bench.setup(engine, program, 0, cfg)

    # Up to 16 frames of 17 words each. Use the wide DMA address space.
    await bench.dma_wide(1, 0, 16 * 17, rx=True)
    await bench.start(0b111)


async def receive(bench, info):
    # Playback holds the final idle level. Allow the last gap check to finish.
    await bench.run(info["clocks"] + 1000)
    if await bench.flags() & (BAD | BUSY):
        return []

    count = (await bench.read(A_DMA1_ADDR)) & 0x3ff
    words = await bench.ram_read(0, count)
    messages = []
    pos = 0
    while pos < count:
        tag, size = words[pos:pos + 2]
        pos += 2
        messages.append({"tag": tag, "data": words[pos:pos + size]})
        pos += size
    return messages
