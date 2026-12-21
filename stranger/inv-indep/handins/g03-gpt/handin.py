"""Shingle Ring transmitter. Both engines receive the same four values."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_PIN_OE, A_PIN_SET


HERE = os.path.dirname(os.path.abspath(__file__))


async def setup(bench):
    program = assemble_file(os.path.join(HERE, "ring.pasm"))
    await bench.write(A_PIN_SET, 0b11)
    await bench.write(A_PIN_OE, 0b11)
    for wire in (0, 1):
        cfg = EngineConfig(clkdiv=99, out_base=wire, set_base=wire, set_count=1,
                           out_right=True, in_right=True, pull_thresh=16, y=wire)
        await bench.setup(wire, program, 0, cfg)
    await bench.start(0b11)


async def send(bench, msg):
    a, b, c, d = msg
    payload = a | (b << 4) | (c << 8) | (d << 12)
    for engine in (0, 1):
        await bench.send(engine, [payload])
