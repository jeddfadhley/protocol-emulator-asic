"""Host interface for the SKEW-PAIR transmitter."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_PIN_OE, A_PIN_OUT

HERE = os.path.dirname(os.path.abspath(__file__))


async def setup(bench):
    await bench.write(A_PIN_OUT, 3)
    await bench.write(A_PIN_OE, 0xff)
    await bench.setup(0, assemble_file(os.path.join(HERE, "feed.pasm")), 0,
                      EngineConfig(in_base=10, out_base=10, out_count=3,
                                   set_base=13, set_count=2, jmp_pin=14))
    await bench.setup(1, assemble_file(os.path.join(HERE, "crc.pasm")), 0,
                      EngineConfig(in_base=10, out_base=2, out_count=8, jmp_pin=14))
    await bench.setup(2, assemble_file(os.path.join(HERE, "wires.pasm")), 0,
                      EngineConfig(in_base=10, out_right=True, jmp_pin=0,
                                   out_count=2, set_count=2, clkdiv=15))
    await bench.start(7, loopback=True)


async def send(bench, msg):
    data = msg["data"]
    await bench.send(0, [len(data), *data])


async def finish(bench):
    # The pull at word 0 is reached only after the last pair was sent.
    while True:
        status = await bench.status(0)
        if status & 0x88ff == 0x0800:  # stalled, PC = 0, TX empty
            return
        await bench.run(256)
