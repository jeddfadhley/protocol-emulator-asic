"""Seesaw receiver. Only lengths and already checked values leave the chip."""
import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_DMA0_ADDR, A_MAC_CTRL

HERE = os.path.dirname(os.path.abspath(__file__))
VALUES = 256
LENGTHS = 512
MAX_MESSAGES = 16


async def setup(bench):
    receiver = assemble_file(os.path.join(HERE, "seesaw.pasm"))
    guard = assemble_file(os.path.join(HERE, "guard.pasm"))
    # Reduction table for one pair of octal digits, addressed by 3*c + pair.
    await bench.ram_write(0, [i % 61 for i in range(3 * 60 + 64)])
    await bench.write(A_MAC_CTRL, 4)  # MAC enabled, engine 0 owns it
    await bench.dma_wide(0, LENGTHS, MAX_MESSAGES, rx=True)
    await bench.setup(0, receiver, 0, EngineConfig(
        in_base=8, jmp_pin=9, out_right=True, timeout=599 - 27,
        x=1, crc_init=VALUES))
    for engine, pin in ((1, 8), (2, 9)):
        await bench.setup(engine, guard, 0, EngineConfig(
            in_base=pin, jmp_pin=pin, timeout=60 - 28))
    await bench.start(7)


async def receive(bench, info):
    # The final sample is driven one clock later, then synchronized (+2).
    # From a gap timeout to DMA commit takes 17 clocks. The earliest read
    # snapshots one clock after it starts. Collect at most the requested
    # number of messages even if the bus is slow and playback holds idle.
    await bench.run(info["clocks"] + 19)
    end = (await bench.read(A_DMA0_ADDR)) & 1023
    count = min(end - LENGTHS, info["messages"])
    if not count:
        return []
    lengths = await bench.ram_read(LENGTHS, count)
    words = await bench.ram_read(VALUES, sum(lengths))
    result = []
    offset = 0
    for n in lengths:
        result.append(words[offset:offset + n])
        offset += n
    return result
