"""Listen to a continuous burst of AC-link output frames on engine 0."""

import os

from pemu import EngineConfig, assemble_file, ctrl, setup_writes
from pemu.host import ext_writes
from pemu.model import A_CTRL, A_DMA0_ADDR, A_DMA0_COUNT, A_RAM_ADDR, A_RAM_DATA


HERE = os.path.dirname(os.path.abspath(__file__))
SDATA_OUT = 10
RX_BIT = 12
LINECFG, BITINC, LINEPH = 0, 1, 2
LINE_ENABLE = 1 << 4
DMA_RX = 1 << 15
WORDS_PER_FRAME = 16


async def setup(bench):
    program = assemble_file(os.path.join(HERE, "ac97.pasm"))
    cfg = EngineConfig(in_base=RX_BIT, autopush=True)
    writes = setup_writes(0, program, 0, cfg)

    # NRZ resynchronizes on either data edge. The first phase step
    # (0x8000) crosses SAMPLE (0x4000) on that very tick, so RX_BIT
    # always tracks SDATA_OUT with one extra clock of latency.
    writes += ext_writes(0, {LINECFG: SDATA_OUT, BITINC: 0x8000, LINEPH: 0x40})
    writes += ext_writes(0, {LINECFG: SDATA_OUT | LINE_ENABLE})
    writes += [
        (A_DMA0_ADDR, DMA_RX),
        (A_DMA0_COUNT, 16 * WORDS_PER_FRAME),
        (A_CTRL, ctrl(enable=1, restart=1)),
    ]
    for address, value in writes:
        await bench.write(address, value)


async def receive(bench, info):
    # Let the last word pass through the input synchronizer, ISR and DMA.
    await bench.run(info["clocks"] + 8)
    await bench.write(A_RAM_ADDR, 0)
    frames = []
    for _ in range(info["messages"]):
        tag = await bench.read(A_RAM_DATA)
        slots = []
        # Five MSB-first words hold four 20-bit slots.
        for _ in range(3):
            group = 0
            for _ in range(5):
                group = (group << 16) | await bench.read(A_RAM_DATA)
            slots.extend((group >> shift) & 0xFFFFF for shift in (60, 40, 20, 0))
        frames.append({"codec": tag & 3, "valid": (tag >> 3) & 0xFFF, "slots": slots})
    return frames
