"""RUNTRIT receiver. The host reads a DMA log of payload bytes and commits."""
import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_DMA1_ADDR


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    configs = (
        ("runs", EngineConfig(in_base=8, jmp_pin=8, timeout=365,
                              x=(-40 & 0xffff), crc_init=(-178 & 0xffff))),
        ("bytes", EngineConfig(crc_in=True, crc_poly=0x0700)),
        ("guard", EngineConfig(in_base=8, timeout=0)),
    )
    for engine, (name, config) in enumerate(configs):
        program = assemble_file(os.path.join(here, name + ".pasm"))
        await bench.setup(engine, program, 0, config)
    await bench.dma_wide(1, 0, 1024, rx=True)
    await bench.start(0b111)


async def receive(bench, info):
    # After sample 400 of a gap, allow 1 playback clock, 2 clocks
    # for synchronization and 23 more to commit through DMA. The
    # register read itself includes at least one pre-read clock.
    await bench.run(info["clocks"] + 25)
    count = (await bench.read(A_DMA1_ADDR)) & 1023
    if await bench.flags() & 0x80:
        return []
    messages = []
    message = []
    for word in await bench.ram_read(0, count):
        if word:
            message.append(word & 0xff)
        else:
            messages.append(message)
            message = []
    return messages
