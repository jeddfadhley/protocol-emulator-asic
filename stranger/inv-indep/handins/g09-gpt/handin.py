"""Even Halves sender. The TX FIFO accepts one unmodified word per frame."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_PIN_OE, A_PIN_OUT


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "even.pasm"))
    cfg = EngineConfig(clkdiv=0, set_base=0, set_count=1, out_base=1, out_count=1)
    await bench.setup(0, program, 0, cfg)
    await bench.write(A_PIN_OUT, 0)
    await bench.write(A_PIN_OE, 0b11)
    await bench.start(1)


async def send(bench, msg):
    await bench.send(0, [msg])
