"""RATIOSTROBE transmitter on engine 0."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_PIN_CLR, A_PIN_OE


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "tx.pasm"))
    cfg = EngineConfig(clkdiv=0, out_base=0, out_count=1, set_base=1, set_count=1,
                       crc_out=True, crc_poly=0x0010)
    await bench.setup(0, program, 0, cfg)
    await bench.write(A_PIN_CLR, 3)
    await bench.write(A_PIN_OE, 3)
    # MOV PINS, ~PINS reads back STB directly and toggles only that output.
    await bench.start(1, loopback=True)


async def send(bench, msg):
    # DMA supplies the raw list length followed by the unmodified words.
    await bench.ram_write(0, [len(msg), *msg])
    await bench.dma(0, 0, len(msg) + 1)
    await bench.drain(0, 1)  # Firmware acknowledges after the final STB edge.
