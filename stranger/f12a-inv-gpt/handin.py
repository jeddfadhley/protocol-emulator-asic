"""ABACUS transmitter on engine 0, LINE on uio[0]."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_PIN_CLR, A_PIN_OE


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "abacus.pasm"))
    cfg = EngineConfig(clkdiv=0, set_count=1, out_count=1)
    await bench.setup(0, program, 0, cfg)
    await bench.write(A_PIN_CLR, 1)
    await bench.write(A_PIN_OE, 1)
    # MOV PINS, ~PINS reads the previous output level internally.
    await bench.start(1, loopback=True)


async def send(bench, msg):
    # The engine takes N immediately, leaving room for all four channels.
    await bench.send(0, [len(msg), *msg])
    await bench.flag_set(1)
    # Keep the next message out of TX until the engine has finished this one.
    await bench.drain(0, 1)
