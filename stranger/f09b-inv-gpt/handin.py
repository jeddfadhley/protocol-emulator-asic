"""Feed the same raw message to the TRIWALK engine for counting and sending."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_PIN_OE, A_PIN_SET


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "triwalk.pasm"))
    cfg = EngineConfig(clkdiv=0, set_count=1, out_count=1,
                       crc_out=True, crc_poly=0x3100)
    await bench.setup(0, program, 0, cfg)
    await bench.write(A_PIN_SET, 1)
    await bench.write(A_PIN_OE, 1)
    await bench.start(1, loopback=True)


async def send(bench, msg):
    words = [msg["node"], *msg["data"]]
    await bench.ram_write(0, words)
    # Firmware acknowledges each pass. Only the second pass drives LINE.
    for _ in range(2):
        await bench.dma(0, 0, len(words))
        await bench.drain(0, 1)
