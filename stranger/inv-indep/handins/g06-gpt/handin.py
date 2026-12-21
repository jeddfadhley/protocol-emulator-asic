"""Common Read. The three receivers and the timing check run on Chronium."""
import os

from pemu import EngineConfig, assemble_file, ctrl
from pemu.model import A_CTRL, A_CTRL2, A_MAC_CTRL

HERE = os.path.dirname(os.path.abspath(__file__))
START, END, ERROR, READY = 1, 2, 4, 128
LEAD = 2000
RESULT = 175


async def setup(bench):
    for engine, name, base, size in (
        (0, "clock_a", 208, 22 * 16),
        (1, "clock_b", 560, 13 * 16),
        (2, "data", 768, 14 * 16),
    ):
        program = assemble_file(os.path.join(HERE, name + ".pasm"))
        config = EngineConfig(in_base=10, jmp_pin=10 if engine == 0 else 8,
                              crc_in=engine != 2,
                              crc_poly=0x8000, timeout=3000, pull_thresh=14)
        await bench.setup(engine, program, 0, config)
        await bench.dma_wide(engine, base, size, rx=True)

    await bench.write(A_MAC_CTRL, 4)  # A owns the MAC first
    # Engine 2 starts in a flag wait. Restart all three on the same edge.
    await bench.write(A_CTRL2, 1)
    await bench.write(A_CTRL, ctrl(enable=3, restart=7))
    await bench.run(800)  # allow A to construct the nominal edge schedule


async def receive(bench, info):
    # Measure the access duration to position the capture gate. Playback
    # stages a sample for one clock, then the input synchronizer takes two.
    t = bench.cycles
    await bench.flag_clr(START)
    write_ticks = bench.cycles - t
    t = bench.cycles
    await bench.flags()
    read_ticks = bench.cycles - t
    await bench.run(LEAD - write_ticks - read_ticks - write_ticks)
    # Model writes commit on the last clock. A fixed-length SPI frame
    # includes clocks after commit. Leave room for the trailing clocks.
    tail = 16 if write_ticks == read_ticks else 0
    await bench.flag_set(START | (1 << 6 if tail else 0))
    await bench.run(max(0, info["clocks"] - LEAD + 3 - write_ticks + tail))
    await bench.flag_set(END)

    for _ in range(min(155, 50 + 20 * info["messages"])):
        await bench.run(12000)
        flags = await bench.flags()
        if flags & ERROR:
            return []
        if flags & READY:
            count, = await bench.ram_read(RESULT, 1)
            if count != info["messages"]:
                return []
            words = await bench.ram_read(RESULT + 1, count)
            return [dict(a=w >> 4, b=(w >> 1) & 7, s=w & 1) for w in words]
    return []
