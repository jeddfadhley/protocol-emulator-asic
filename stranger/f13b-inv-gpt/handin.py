"""WEAVE-8 receiver. Engine 0 delivers length-prefixed messages by DMA."""

import os

from pemu import EngineConfig, assemble_file
from pemu.host import ctrl2, ext_writes
from pemu.model import A_CTRL2, A_DMA0_ADDR, A_MAC_CTRL, R_TIME, engine_base

HERE = os.path.dirname(os.path.abspath(__file__))
OUTPUT = 512
END = 1 << 4
_marker_lead = 0

# Fixed ROM image for the engine's RD command. The radius-one balls
# around the 16 legal words are disjoint (minimum distance four).
CODEBOOK = (0x00, 0x17, 0x2B, 0x3C, 0x4D, 0x5A, 0x66, 0x71,
            0x8E, 0x99, 0xA5, 0xB2, 0xC3, 0xD4, 0xE8, 0xFF)


def correction_rom():
    table = [0xFFFF] * 256
    for nibble, word in enumerate(CODEBOOK):
        table[word] = nibble
        for i in range(8):
            table[word ^ (1 << i)] = nibble
    return table


async def quiet_detector(bench, engine, pin, clocks):
    # NRZI, re-sync both ways. Threshold 256 is crossed on the edge,
    # then 65536 + 256 is crossed on the (clocks + 1)th increment.
    cfg = pin | (1 << 5)
    await bench.apply(ext_writes(engine, {0: cfg, 1: 65536 // clocks, 2: 1}))
    await bench.apply(ext_writes(engine, {0: cfg | 0x10}))


async def setup(bench):
    global _marker_lead
    for engine, (name, cfg) in enumerate((
        ("weave", EngineConfig(in_base=9, jmp_pin=8, crc_init=1, pull_thresh=6)),
        ("spacing", EngineConfig(jmp_pin=12, timeout=24)),
        ("guard", EngineConfig(in_base=8, jmp_pin=12)),
    )):
        program = assemble_file(os.path.join(HERE, name + ".pasm"))
        await bench.setup(engine, program, 0, cfg)
    await bench.ram_write(0, correction_rom())
    await bench.write(A_MAC_CTRL, 4)  # enabled, owner 0
    await bench.dma_wide(0, OUTPUT, 16 * 17, rx=True)
    await quiet_detector(bench, 1, 8, 37)
    await quiet_detector(bench, 2, 9, 21)
    await bench.write(A_CTRL2, ctrl2(enable=4, restart=4))
    await bench.start(3)

    # Calibrate host latency while idle. The TIME snapshot just
    # after restart is zero on a direct bus, or the extra access latency
    # with symmetric padding. SPI reads snapshot earlier than writes land,
    # so this advances the marker conservatively there.
    _marker_lead = await bench.read(engine_base(0) + R_TIME)


async def receive(bench, info):
    # The end flag supplies the capture boundary missing from the wires.
    await bench.run(info["clocks"] + 1 - _marker_lead)
    await bench.flag_set(END)
    await bench.run(200)
    if await bench.flags() & 0x0E:
        return None

    end = (await bench.read(A_DMA0_ADDR)) & 1023
    words = iter(await bench.ram_read(OUTPUT, end - OUTPUT))
    return [[next(words) for _ in range(length)] for length in words]
