"""SEESAW transmitter. The packet RAM holds a length and unmodified bytes."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_PIN_CLR, A_PIN_OE


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "seesaw.pasm"))
    cfg = EngineConfig(clkdiv=4, set_base=0, set_count=2, pull_thresh=8,
                       crc_out=True, crc_poly=0x0100)
    await bench.setup(0, program, 0, cfg)
    await bench.write(A_PIN_CLR, 3)
    await bench.write(A_PIN_OE, 3)
    await bench.start(1)


async def send(bench, msg):
    words = [len(msg), *msg]
    await bench.ram_write(0, words)
    await bench.dma(0, 0, len(words))
    # Wait for the engine's completion word before reusing the RAM.
    await bench.drain(0, 1)
