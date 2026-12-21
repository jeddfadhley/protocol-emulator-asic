"""Chronium TALLYHOP answerer. The engine publishes only accepted records."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_DMA0_ADDR, A_MAC_CTRL, A_RAM_ADDR, A_RAM_DATA


HERE = os.path.dirname(os.path.abspath(__file__))
RECORDS = 128


async def setup(bench):
    program = assemble_file(os.path.join(HERE, "answer.pasm"))
    cfg = EngineConfig(set_count=1, out_count=1, out_right=True, timeout=599)
    await bench.setup(0, program, 0, cfg)
    await bench.write(A_MAC_CTRL, 4)
    await bench.dma_wide(0, RECORDS, 896, rx=True)
    await bench.start(1)


async def receive(bench, info):
    await bench.run(info["clocks"] + 6000)
    end = (await bench.read(A_DMA0_ADDR)) & 1023
    await bench.write(A_RAM_ADDR, RECORDS)
    records = []
    remaining = (end - RECORDS) & 1023
    while remaining:
        header = await bench.read(A_RAM_DATA)
        size = header & 7
        data = [await bench.read(A_RAM_DATA) for _ in range(size)]
        records.append({"try": header >> 7, "tag": (header >> 3) & 15, "data": data})
        remaining -= 1 + size
    return records
