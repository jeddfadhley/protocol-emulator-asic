"""TALLY receiver. The engines leave payload bytes and end tags in packet RAM."""
import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_DMA1_ADDR

HERE = os.path.dirname(os.path.abspath(__file__))
END = 0xffff


async def setup(bench):
    programs = [
        ("clock", EngineConfig(jmp_pin=9, out_right=True, timeout=280,
                               crc_init=160, crc_init_x=240)),
        ("frame", EngineConfig(jmp_pin=9, crc_out=True, crc_poly=0x0100)),
        ("data", EngineConfig(in_base=9, jmp_pin=8, timeout=12)),
    ]
    for engine, (name, config) in enumerate(programs):
        program = assemble_file(os.path.join(HERE, name + ".pasm"))
        await bench.setup(engine, program, 0, config)
    await bench.dma_wide(1, 0, 1023, rx=True)
    await bench.start(7)


async def receive(bench, info):
    # The last CLK fall may be at the very end of playback.
    await bench.run(info["clocks"] + 700)
    await bench.push(1, 1)  # request the final idle check
    await bench.run(16)
    if await bench.flags() & 0x80:
        return []

    count = (await bench.read(A_DMA1_ADDR)) & 1023
    messages = []
    current = []
    for word in await bench.ram_read(0, count):
        if word == END:
            messages.append(current)
            current = []
        else:
            current.append(word)
    return messages
