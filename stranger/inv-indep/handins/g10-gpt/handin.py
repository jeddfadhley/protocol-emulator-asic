"""Chronium receiver for Patch Panel."""
import os

from pemu import EngineConfig, assemble_file, ctrl
from pemu.model import A_CTRL, A_CTRL2, A_DMA0_ADDR, A_DMA1_ADDR, A_FLAGS, A_MAC_CTRL

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = 128
ERROR = 1
DONE = 4


async def setup(bench):
    # The direct bus (including padded accesses) commits a write on its
    # last clock. SPI commits inside the frame. Bound its remaining clocks
    # from the frame duration and the 23 SCK periods before the last bit.
    start = bench.cycles
    await bench.read(A_FLAGS)
    read_ticks = bench.cycles - start
    start = bench.cycles
    await bench.write(A_MAC_CTRL, 5)  # engine 1 owns the RAM port
    write_ticks = bench.cycles - start
    tail = max(0, write_ticks - 23 * 8) if read_ticks == write_ticks else 0

    capture = assemble_file(os.path.join(HERE, "capture.pasm"))
    decode = assemble_file(os.path.join(HERE, "decode.pasm"))
    guard = assemble_file(os.path.join(HERE, "guard.pasm"))
    await bench.setup(0, capture, 0, EngineConfig(in_base=8, autopush=True, timeout=16000))
    await bench.setup(1, decode, 0, EngineConfig(
        out_right=True, pull_thresh=10, x=196, y=3 + tail,
        crc_init=256, crc_init_x=(-204 & 0xffff)))
    await bench.setup(2, guard, 0, EngineConfig(in_base=8, jmp_pin=8, timeout=4096))
    await bench.dma_wide(0, 256, 704, rx=True)
    await bench.dma_wide(1, RESULTS, 64, rx=True)
    await bench.write(A_CTRL2, 1)
    await bench.write(A_CTRL, ctrl(enable=3, restart=7))


async def receive(bench, info):
    # Supply only the capture extent. All timestamps stay inside the chip.
    await bench.run(info["clocks"] + 8)
    end = await bench.read(A_DMA0_ADDR)
    await bench.push(1, info["clocks"] & 0xffff)
    await bench.push(1, end)
    while True:
        await bench.run(4096)
        flags = await bench.flags()
        if flags & ERROR:
            return []
        if flags & DONE:
            break

    count = (await bench.read(A_DMA1_ADDR) & 1023) - RESULTS
    words = await bench.ram_read(RESULTS, count)
    return [[[w >> 7 & 7, w & 7, w >> 3 & 15] for w in words[i:i+4]]
            for i in range(0, count, 4)]
