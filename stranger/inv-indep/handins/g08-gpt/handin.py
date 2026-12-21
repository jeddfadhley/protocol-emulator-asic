"""Trailheads receiver. One DMA word per reading, in transmission frame order."""

import os

from pemu import EngineConfig, assemble_file


HERE = os.path.dirname(os.path.abspath(__file__))
IDLE = 1 << 4
ERROR = 1 << 6
END = 1 << 7


async def setup(bench):
    # The gap WAIT starts 15 ticks after the stop's falling edge.
    edges = EngineConfig(in_base=8, jmp_pin=8, timeout=1955 - 15,
                         crc_init=92, crc_init_x=105)
    readings = EngineConfig(in_base=8, crc_in=True, crc_poly=0x8000)
    guard = EngineConfig(in_base=8, jmp_pin=8, timeout=69)
    for engine, (name, cfg) in enumerate((
            ("edges", edges), ("readings", readings), ("guard", guard))):
        program = assemble_file(os.path.join(HERE, name + ".pasm"))
        await bench.setup(engine, program, 0, cfg)
    await bench.dma(1, 0, 96, rx=True)
    await bench.flag_set(IDLE)
    await bench.start(7)


async def receive(bench, info):
    # Schedule the end marker. Both model accesses have the same optional
    # front padding before their 1- and 3-clock operations. For SPI the
    # two frames take equal time. Allow at least the first 23 bit periods
    # before the final write bit, without assuming a specific CS hold time.
    start = bench.cycles
    await bench.flag_set(0)
    written = bench.cycles
    await bench.flags()
    write = written - start
    read = bench.cycles - written
    lead = write - 1 if read == write + 2 else min(write - 1, 23 * 8)

    # Playback drives each sample for the following clock. The last one
    # reaches the engine at start + clocks + 2. END wakes a short gap WAIT.
    await bench.run(start + info["clocks"] + 2 - lead - bench.cycles)
    await bench.flag_set(END)
    await bench.run(64)
    flags = await bench.flags()
    if flags & ERROR or not flags & IDLE:
        return []
    count, _ = await bench.dma_state(1)
    if count != 6 * info["messages"]:
        return []
    words = await bench.ram_read(0, count)
    return [words[i:i + 6] for i in range(0, count, 6)]
