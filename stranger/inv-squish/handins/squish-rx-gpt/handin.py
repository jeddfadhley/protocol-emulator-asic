"""SQUISH receiver. The host supplies the capture boundary and reads framed bytes."""
import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_DMA1_ADDR

HERE = os.path.dirname(os.path.abspath(__file__))
STOP = 1 << 5
ERROR = 1 << 7
END_MSG = 0xffff


async def setup(bench):
    global stop_lead
    for engine, name, cfg in (
        (0, "symbols", EngineConfig(in_base=8, jmp_pin=8, timeout=242 - 34)),
        (1, "bytes", EngineConfig(crc_init=1)),
        (2, "runt", EngineConfig(in_base=8, jmp_pin=8, timeout=33)),
    ):
        await bench.setup(engine, assemble_file(os.path.join(HERE, name + ".pasm")), 0, cfg)
    await bench.dma_wide(1, 0, 1023, rx=True)

    # Measure bus call durations during setup. On the model a write lands
    # on the final clock, including when both calls have a common delay.
    t = bench.cycles
    await bench.flags()
    read_ticks = bench.cycles - t
    t = bench.cycles
    await bench.flag_clr(STOP)
    write_ticks = bench.cycles - t
    # SPI has equal read/write frame lengths. The 24th rising SCK
    # edge is at least 23 full periods after the first (ISA section 4).
    # Use this lower bound so the marker cannot arrive early.
    stop_lead = write_ticks if read_ticks == write_ticks + 2 else 23 * 8
    await bench.start(7)


async def receive(bench, info):
    # The runner includes the idle lead in clocks. Signal the end once.
    await bench.run(max(0, info["clocks"] - stop_lead))
    await bench.flag_set(STOP)
    await bench.run(300)  # let even a last-sample flip reach the trap
    if await bench.flags() & ERROR:
        return []

    count = await bench.read(A_DMA1_ADDR) & 0x3ff
    messages = []
    current = []
    for word in await bench.ram_read(0, count):
        if word == END_MSG:
            messages.append(current)
            current = []
        else:
            current.append(word)
    return messages
