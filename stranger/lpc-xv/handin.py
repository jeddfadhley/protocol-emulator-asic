"""Passive LPC target-read receiver."""

import os

from pemu import EngineConfig, assemble_file


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "lpc.pasm"))
    cfg = EngineConfig(clkdiv=0, in_base=8, jmp_pin=10, autopush=True, push_thresh=16)
    await bench.setup(0, program, 0, cfg)
    await bench.dma(0, 0, 128, rx=True)
    await bench.start(1)


async def receive(bench, info):
    # Let DMA collect the entire burst before using the RAM port.
    await bench.run(info["clocks"] + 8)
    _, remaining = await bench.dma_state(0)
    count = 128 - remaining
    if count != 3 * info["messages"]:
        raise ValueError(f"LPC capture contained {count} words")

    words = await bench.ram_read(0, count)
    cycles = {0: "io_read", 4: "mem_read"}
    messages = []
    for i in range(0, count, 3):
        hi, lo, reply = words[i:i + 3]
        messages.append({
            "cycle": cycles[reply >> 8],
            "addr": (hi << 16) | lo,
            "data": reply & 0xff,
        })
    return messages
