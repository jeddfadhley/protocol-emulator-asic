"""Send raw SEESAW messages to the two-engine transmitter."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_PIN_OE


HERE = os.path.dirname(os.path.abspath(__file__))


async def setup(bench):
    tx = assemble_file(os.path.join(HERE, "tx.pasm"))
    check = assemble_file(os.path.join(HERE, "check.pasm"))
    await bench.setup(0, tx, 0, EngineConfig(
        clkdiv=4, set_base=0, set_count=2, out_base=8, out_count=8, in_base=8))
    await bench.setup(1, check, 0, EngineConfig(
        out_base=8, out_count=8, in_base=0, jmp_pin=15, pull_thresh=8))
    await bench.write(A_PIN_OE, 3)  # A and B both reset low
    await bench.start(0b11, loopback=True)


async def send(bench, msg):
    await bench.send(0, [len(msg), *msg])


async def finish(bench):
    # At word 0 with the FIFO empty and PULL stalled, even the last
    # check byte and trailing A pulse have gone out.
    while True:
        status = await bench.status(0)
        if status & (1 << 11) and status & 0xff == 0:
            return
        await bench.run(100)
