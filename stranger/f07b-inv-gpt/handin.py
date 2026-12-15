"""Receive SEESAW records from the packet RAM."""
import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_DMA0_ADDR, A_MAC_CTRL, A_RAM_ADDR, A_RAM_DATA


_HERE = os.path.dirname(os.path.abspath(__file__))
_RECORDS = 32


async def setup(bench):
    programs = [
        ("edges", EngineConfig(in_base=8, jmp_pin=9, out_right=True,
                               timeout=150 - 28, crc_init=500 - 18, x=1)),
        ("bursts", EngineConfig(crc_init=1, timeout=1000)),
        ("frame", EngineConfig(crc_in=True, crc_poly=0x1D00)),
    ]
    for engine, (name, config) in enumerate(programs):
        program = assemble_file(os.path.join(_HERE, name + ".pasm"))
        await bench.setup(engine, program, 0, config)

    await bench.ram_write(16, [0, 0])  # length and CRC error counters
    await bench.write(A_MAC_CTRL, 4 | 2)  # enable, owner 2
    await bench.dma_wide(2, _RECORDS, 256, rx=True)
    await bench.dma_wide(1, 288, 256, rx=True)  # burst diagnostics
    await bench.dma_wide(0, 544, 480, rx=True)  # edge diagnostics
    await bench.start(7)


async def receive(bench, info):
    # Playback holds the final sample. Allow for silence detection,
    # checks and the copy of up to 15 payload words by engine 2.
    await bench.run(info["clocks"] + 500)
    end = await bench.banked(2, lambda: bench.read(A_DMA0_ADDR))
    remaining = (end & 1023) - _RECORDS
    await bench.write(A_RAM_ADDR, _RECORDS)
    messages = []
    while remaining:
        size = await bench.read(A_RAM_DATA)
        tag = await bench.read(A_RAM_DATA)
        data = [await bench.read(A_RAM_DATA) for _ in range(size)]
        remaining -= size + 2
        messages.append({"tag": tag, "data": data})
    return messages
