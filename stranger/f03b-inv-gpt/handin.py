"""TESSERA receiver. Packet RAM holds a fixed width table and RX records."""
import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_DMA1_ADDR, A_MAC_CTRL


HERE = os.path.dirname(os.path.abspath(__file__))
RECORDS = 256


async def setup(bench):
    # Constants for timing.pasm. Address is LOW-1. A zero entry is
    # invalid. Bit 1 marks a valid entry, bits 15 and 0 carry the digit.
    widths = [0] * 170
    widths[32:47] = [0x0002] * 15
    widths[71:88] = [0x0003] * 17
    widths[110:129] = [0x8002] * 19
    widths[149:170] = [0x8003] * 21
    await bench.ram_write(0, widths)

    timing = EngineConfig(in_base=8, jmp_pin=8, timeout=592 - 16,
                          x=(-186) & 0xffff, y=(-82) & 0xffff, crc_init_x=170)
    fields = EngineConfig(out_right=True, pull_thresh=6)
    guard = EngineConfig(in_base=8, jmp_pin=8)
    for i, (name, cfg) in enumerate((("timing", timing), ("fields", fields),
                                     ("guard", guard))):
        program = assemble_file(os.path.join(HERE, name + ".pasm"))
        await bench.setup(i, program, 0, cfg)
    await bench.write(A_MAC_CTRL, 4)  # engine 0 owns the RAM lookup port
    await bench.dma_wide(1, RECORDS, 1024 - RECORDS, rx=True)
    await bench.start(7)


async def receive(bench, info):
    await bench.run(info["clocks"])
    await bench.push(0, 0)  # end of capture, even if LINE stays high
    await bench.run(64)  # allow for input synchronization, final check and DMA
    if await bench.flags():  # only a successful idle receiver has all flags clear
        return []
    end = (await bench.read(A_DMA1_ADDR)) & 1023
    words = await bench.ram_read(RECORDS, end - RECORDS)

    # Firmware writes ch, v1, ..., vk, k. Walk backwards from each count.
    messages = []
    while words:
        count = words.pop()
        values = words[-count:]
        del words[-count:]
        messages.append({"ch": words.pop(), "vals": values})
    messages.reverse()
    return messages
