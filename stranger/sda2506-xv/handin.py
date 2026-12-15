"""Passive SDA 2506-5 monitor on engine 0."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_DMA0_ADDR, A_RAM_ADDR, A_RAM_DATA


HERE = os.path.dirname(os.path.abspath(__file__))
OPS = ("read", "write", "erase")


async def setup(bench):
    program = assemble_file(os.path.join(HERE, "monitor.pasm"))
    cfg = EngineConfig(in_base=9, jmp_pin=8, in_right=True)
    await bench.setup(0, program, 0, cfg)
    await bench.write(A_RAM_ADDR, 0)
    await bench.dma_wide(0, 0, 0x7FF, rx=True)
    await bench.start(1)


async def receive(bench, info):
    # Both the host port and RX DMA wrap at 1024 words. Drain periodically
    # so even a long stream of minimum-length reads fits in packet RAM.
    end = bench.cycles + info["clocks"] + 32
    messages = []
    while True:
        if bench.cycles < end:
            await bench.run(min(1_000_000, end - bench.cycles))
        final = bench.cycles >= end
        # A snapshot may fall between the two pushes. Leave a lone word
        # in RAM until the next snapshot shows a complete pair.
        head = (await bench.read(A_DMA0_ADDR)) & 1023
        available = (head - 2 * len(messages)) & 1023
        for _ in range(available // 2):
            fields = await bench.read(A_RAM_DATA)
            op = OPS[await bench.read(A_RAM_DATA)]
            msg = {"op": op, "addr": fields & 0x7F}
            if op != "erase":
                msg["data"] = fields >> 8
            messages.append(msg)
        if final:
            return messages
