"""Pocket Argument transmitter on engine 0."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_PIN_OE


HERE = os.path.dirname(os.path.abspath(__file__))


async def setup(bench):
    program = assemble_file(os.path.join(HERE, "tx.pasm"))
    config = EngineConfig(
        clkdiv=9, side_base=0, out_base=1, out_count=1,
        pull_thresh=8, crc_poly=0x8000, crc_in=True, crc_out=True,
    )
    await bench.setup(0, program, 0, config)
    await bench.write(A_PIN_OE, 0b11)  # CLK and DATA both reset low
    await bench.start(1)


async def send(bench, msg):
    await bench.send(0, [(msg["opcode"] << 8) | msg["argument"]])
