"""ORDINAL-4 sender. Engine 0 takes a length and raw bytes from its FIFO."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_MAC_CTRL, A_PIN_OE, A_PIN_SET

HERE = os.path.dirname(os.path.abspath(__file__))


async def setup(bench):
    program = assemble_file(os.path.join(HERE, "ordinal.pasm"))
    cfg = EngineConfig(clkdiv=1, set_base=0, set_count=4, in_right=True)
    await bench.setup(0, program, 0, cfg)
    await bench.write(A_MAC_CTRL, 4)  # Enable scalar arithmetic for engine 0.
    await bench.write(A_PIN_SET, 0xF)
    await bench.write(A_PIN_OE, 0xF)
    await bench.start(1)


async def send(bench, msg):
    data = msg["data"]
    words = [(len(data) << 8) | msg["tag"]]
    for i in range(0, len(data), 2):
        second = data[i + 1] if i + 1 < len(data) else 0
        words.append((data[i] << 8) | second)
    await bench.send(0, words)
