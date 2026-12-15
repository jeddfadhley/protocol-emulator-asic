"""PLAID transmitter on Chronium engine 0."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_MAC_CTRL, A_PIN_CLR, A_PIN_OE


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "plaid.pasm"))
    cfg = EngineConfig(
        clkdiv=4, side_base=0, out_base=1, out_count=1, set_base=1, set_count=1,
        crc_out=True, crc_poly=0x8000,
    )
    await bench.setup(0, program, 0, cfg)
    await bench.write(A_MAC_CTRL, 0x4)  # Enable packet RAM access for engine 0.
    await bench.write(A_PIN_CLR, 0b11)
    await bench.write(A_PIN_OE, 0b11)
    await bench.start(1)


async def send(bench, msg):
    await bench.send(0, [len(msg), *msg])
    await bench.drain(0, 1)  # Firmware acknowledges after the idle gap.
