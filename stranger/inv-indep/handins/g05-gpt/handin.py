"""Last Standing transmitter. Each TX word holds one complete message."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_PIN_OE

HERE = os.path.dirname(os.path.abspath(__file__))


async def setup(bench):
    program = assemble_file(os.path.join(HERE, "last_standing.pasm"))
    # SET drives C, MOV drives D. One engine tick is five chip clocks.
    config = EngineConfig(clkdiv=4, set_base=0, set_count=1,
                          out_base=1, out_count=1, out_right=True)
    await bench.setup(0, program, 0, config)
    await bench.write(A_PIN_OE, 0b11)  # Both output latches reset low.
    await bench.start(1)


async def send(bench, msg):
    word = sum(value << (3 * index) for index, value in enumerate(msg))
    await bench.send(0, [word])
