"""Collect complete Qi bytes and packet delimiters from engine 0."""
import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_DMA0_ADDR


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "qi.pasm"))
    config = EngineConfig(clkdiv=499, in_base=8, jmp_pin=8, in_right=True,
                          timeout=40)
    await bench.setup(0, program, 0, config)
    # At most 10 * (header + 27 data + checksum + delimiter) words.
    await bench.dma_wide(0, 0, 300, rx=True)
    await bench.start(1)


async def receive(bench, info):
    await bench.run(info["clocks"])
    count = (await bench.read(A_DMA0_ADDR)) & 0x3ff
    messages = []
    packet = []
    for word in await bench.ram_read(0, count):
        if word == 0xffff:
            messages.append(packet[:-1])  # drop checksum
            packet = []
        else:
            packet.append(word)
    return messages
