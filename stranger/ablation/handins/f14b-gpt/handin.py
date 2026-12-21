"""SEESAW transmitter. Engine 0 takes a byte count and packed byte pairs."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_PIN_OE, A_PIN_OUT


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "seesaw.pasm"))
    await bench.setup(0, program, 0, EngineConfig(set_base=0, set_count=2))
    await bench.write(A_PIN_OUT, 0)
    await bench.write(A_PIN_OE, 3)
    await bench.start(1)


async def send(bench, msg):
    words = [len(msg)]
    for i in range(0, len(msg), 2):
        # The engine ignores the unused low byte on odd lengths.
        low = msg[i + 1] if i + 1 < len(msg) else 0
        words.append((msg[i] << 8) | low)
    await bench.send(0, words)
