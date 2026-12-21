"""Threaded Scan receiver. Packet RAM holds already ordered ID/reading pairs."""

import os

from pemu import EngineConfig, assemble_file

HERE = os.path.dirname(os.path.abspath(__file__))


async def setup(bench):
    for engine, (name, config) in enumerate((
        ("edges", dict(x=800, timeout=1999, crc_init=15999,
                       crc_in=True, crc_poly=0x0100)),
        ("pack", dict(y=129, timeout=99)),
        ("rate", dict(timeout=14999)),
    )):
        program = assemble_file(os.path.join(HERE, name + ".pasm"))
        cfg = EngineConfig(in_base=8, jmp_pin=8, out_right=True, **config)
        await bench.setup(engine, program, 0, cfg)
    await bench.dma_wide(0, 128, 801, rx=True)
    await bench.write(0x7A, 4 | 1)  # packing engine owns the MAC first
    await bench.start(7)
    # Arm for sample 0 after 2000 lead clocks and the input pipeline.
    await bench.push(0, 1998)


async def receive(bench, info):
    # The kit counts the lead in clocks. Place a TX end marker 64 clocks
    # past playback and include a correction for its delivery latency.
    start = bench.cycles
    await bench.flags()
    read_ticks = bench.cycles - start
    await bench.flag_clr(0)
    write_ticks = bench.cycles - start - read_ticks
    if read_ticks == write_ticks + 2:
        # Direct bus with optional padding before each access.
        latency = write_ticks
    else:
        # SPI strobe is inside the transaction. Allow for at least the
        # 23 full SCK periods preceding the last rising edge.
        latency = min(write_ticks, 23 * 8)
    await bench.run(info["clocks"] + 64 - (bench.cycles - start))
    await bench.push(0, (4 - 64 - latency) & 0xffff)

    for _ in range(60):
        await bench.run(30000)
        flags = await bench.flags()
        if flags & 1:
            return []
        if flags & 32:
            break
    else:
        return []
    if not flags & 64:  # all idle
        return []
    end, = await bench.ram_read(0, 1)
    words = await bench.ram_read(32, end - 32)
    pairs = [[word >> 6, word & 63] for word in words]
    return [pairs[i:i + 4] for i in range(0, len(pairs), 4)]
