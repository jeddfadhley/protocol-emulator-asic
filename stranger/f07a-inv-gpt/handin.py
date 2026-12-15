"""TRITOGGLE transmitter. Only the length and packed bytes cross the FIFO."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_PIN_CLR, A_PIN_OE


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "tritoggle.pasm"))
    cfg = EngineConfig(out_count=2, autopull=True, crc_out=True, crc_poly=0x3100)
    await bench.setup(0, program, 0, cfg)
    await bench.write(A_PIN_CLR, 3)
    await bench.write(A_PIN_OE, 3)
    await bench.start(1, loopback=True)


async def send(bench, msg):
    # One length word, then two bytes per word in message order.
    words = [len(msg)]
    for i in range(0, len(msg), 2):
        low = msg[i + 1] if i + 1 < len(msg) else 0
        words.append((msg[i] << 8) | low)
    await bench.send(0, words)
