"""SEESAW receiver. The DMA stream contains payload bytes and end markers."""
import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_DMA1_ADDR

HERE = os.path.dirname(os.path.abspath(__file__))
END = 0xFFFF


async def setup(bench):
    programs = (
        ("measure.pasm", EngineConfig(in_base=8, jmp_pin=8, timeout=959)),
        ("frame.pasm", EngineConfig(pull_thresh=8, crc_out=True,
                                    crc_poly=0x0100, crc_init_x=(-951 & 0xFFFF),
                                    timeout=3200)),
        ("guard.pasm", EngineConfig(in_base=8, jmp_pin=8, timeout=37)),
    )
    for engine, (name, config) in enumerate(programs):
        await bench.setup(engine, assemble_file(os.path.join(HERE, name)), 0, config)
    await bench.dma_wide(1, 0, 1024, rx=True)
    await bench.start(7)


async def receive(bench, info):
    # Mark the end of the capture, since the bench holds the last
    # level indefinitely. Budget one bus transaction for the marker.
    start = bench.cycles
    await bench.flag_set(0)
    write_clocks = bench.cycles - start
    # One clock of bench drive latency and two synchronizer clocks.
    await bench.run(info["clocks"] + 3 - 2 * write_clocks)
    await bench.flag_set(1 << 6)
    await bench.run(3400)
    if await bench.flags() & 0x30:  # error or unfinished HIGH
        return []
    count = (await bench.read(A_DMA1_ADDR)) & 1023
    messages = []
    payload = []
    for word in await bench.ram_read(0, count):
        if word == END:
            messages.append(payload)
            payload = []
        else:
            payload.append(word)
    return messages
