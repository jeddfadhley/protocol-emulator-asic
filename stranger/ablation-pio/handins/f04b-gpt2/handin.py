"""TURNSTILE transmitter. The host supplies address, length, then raw bytes."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_PIN_OE, A_PIN_OUT

HERE = os.path.dirname(os.path.abspath(__file__))


async def setup(bench):
    # Internal loopback carries byte[7:0] on pins 14..7, last on 15,
    # direction on 2 and park on 3. A and B idle high on pins 0 and 1.
    await bench.write(A_PIN_OUT, 3)
    await bench.write(A_PIN_OE, 0x8F)
    programs = [
        ("frame.pasm", EngineConfig(out_base=7, out_count=8, side_base=15,
                                    jmp_pin=14, out_right=True, autopull=True,
                                    pull_thresh=8)),
        ("stuff.pasm", EngineConfig(in_base=7, set_base=2, set_count=2,
                                    out_right=True, pull_thresh=8)),
        ("turn.pasm", EngineConfig(clkdiv=1, out_count=2, set_count=2,
                                   out_right=True, jmp_pin=3)),
    ]
    for engine, (filename, cfg) in enumerate(programs):
        program = assemble_file(os.path.join(HERE, filename))
        await bench.setup(engine, program, 0, cfg)
    await bench.start(7, loopback=True)


async def send(bench, msg):
    data = msg["data"]
    await bench.send(0, [msg["addr"], len(data), *data])
