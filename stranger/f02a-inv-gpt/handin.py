"""Chronium HEXPAIR receiver. Packet RAM contains decoded symbols and delimiters."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_DMA1_ADDR, A_MAC_CTRL

HERE = os.path.dirname(os.path.abspath(__file__))
OUTPUT = 32
ERROR = 1 << 7


async def setup(bench):
    # slots.pasm compares m+50 with [lower[q], upper[q]). Only the last
    # point of k=11 rounds to q=12. Other out-of-range bins are empty.
    lower = [0xffff] * 32
    upper = [0] * 32
    for q in range(1, 13):
        k = min(q, 11)
        lower[q] = 50 + 96 * k - 6
        upper[q] = 50 + 104 * k + 6 + 1
    await bench.ram_write(0, lower)
    await bench.ram_write(1024 - len(upper), upper[::-1])
    await bench.write(A_MAC_CTRL, 4)  # enable MAC for engine 0
    await bench.dma_wide(1, OUTPUT, 16 * 26, rx=True)

    configs = [
        ("slots", EngineConfig(in_base=8, jmp_pin=8, out_right=True,
                               x=10486, y=20, crc_init=52, timeout=2947)),
        ("pairs", EngineConfig(crc_out=True, crc_poly=5 << 11)),
        ("minimum", EngineConfig(in_base=8, jmp_pin=8, timeout=31)),
    ]
    for engine, (name, cfg) in enumerate(configs):
        program = assemble_file(os.path.join(HERE, name + ".pasm"))
        await bench.setup(engine, program, 0, cfg)
    await bench.start(7)


async def receive(bench, info):
    # Allow an unfinished frame to trap even if the last sample was a fall.
    await bench.run(info["clocks"] + 3100)
    if await bench.flags() & ERROR:
        return [{"error": "invalid HEXPAIR capture"}]
    end = (await bench.read(A_DMA1_ADDR)) & 1023
    messages = []
    message = []
    for word in await bench.ram_read(OUTPUT, end - OUTPUT):
        if word == 0xffff:
            messages.append(message)
            message = []
        else:
            message.append(word)
    return messages
