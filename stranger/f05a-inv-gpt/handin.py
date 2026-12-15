"""GAPQUAD-251 transmitter on engine 0, DATA on uio[0]."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_PIN_OE, A_PIN_SET


async def setup(bench):
    folder = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(folder, "gapquad.pasm"))
    await bench.setup(0, program, 0, EngineConfig(clkdiv=0, set_base=0, set_count=1))
    await bench.write(A_PIN_SET, 1)
    await bench.write(A_PIN_OE, 1)
    await bench.start(1)


async def send(bench, msg):
    # One raw byte per RAM word. Keep the next message out of the FIFO
    # until the engine acknowledges the end of this frame.
    await bench.ram_write(0, msg)
    await bench.dma(0, 0, len(msg))
    await bench.drain(0, 1)
