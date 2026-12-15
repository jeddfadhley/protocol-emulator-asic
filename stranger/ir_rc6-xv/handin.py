"""Chronium RC-6 mode 0 receiver on engine 0."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_DMA0_ADDR, A_RAM_ADDR, A_RAM_DATA, DMA_FOREVER, PRAM_WORDS


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "rc6.pasm"))
    cfg = EngineConfig(clkdiv=999, in_base=8, jmp_pin=8, timeout=100)
    await bench.setup(0, program, 0, cfg)
    await bench.write(A_RAM_ADDR, 0)
    await bench.dma_wide(0, 0, DMA_FOREVER, rx=True)
    await bench.start(1)


async def receive(bench, info):
    # The final edge can be the last bit's midpoint. Allow the two PUSHes
    # and the RX DMA transfers to finish before taking the final snapshot.
    end = bench.cycles + info["clocks"] + 50_000
    words = []

    async def collect():
        # Both RAM pointers advance modulo 1024. Only read completed words.
        head = (await bench.read(A_DMA0_ADDR)) % PRAM_WORDS
        for _ in range((head - len(words)) % PRAM_WORDS):
            words.append(await bench.read(A_RAM_DATA))

    # A frame takes over a million clocks. Drain before a full lap on long
    # streams. Once the remainder fits, even a long idle needs no polling.
    interval = 500_000_000
    while (2 * info["messages"] - len(words) >= PRAM_WORDS
           and end - bench.cycles > interval):
        await bench.run(interval)
        await collect()
    await bench.run(max(0, end - bench.cycles))
    await collect()

    return [{"toggle": toggle & 1, "address": data >> 8, "command": data & 0xff}
            for data, toggle in zip(words[::2], words[1::2])]
