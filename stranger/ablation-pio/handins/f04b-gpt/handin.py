"""TURNSTILE transmitter for plain PIO."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_PIN_OE, A_PIN_OUT

HERE = os.path.dirname(os.path.abspath(__file__))
DONE = 1 << 2


async def setup(bench):
    programs = [
        ("bytes.pasm", EngineConfig(out_right=True, out_base=7, out_count=8,
                                    jmp_pin=14, side_base=15)),
        ("frame.pasm", EngineConfig(in_base=7, out_right=True, pull_thresh=8,
                                    jmp_pin=2, side_base=3)),
        ("steps.pasm", EngineConfig(in_base=3, out_right=True, jmp_pin=4,
                                    set_base=0, set_count=3)),
    ]
    for engine, (name, config) in enumerate(programs):
        await bench.setup(engine, assemble_file(os.path.join(HERE, name)), 0, config)

    # A and B high, parked high. Enable the loopback links on 2..4 and 7.
    await bench.write(A_PIN_OUT, 0b111)
    await bench.write(A_PIN_OE, 0b10011111)
    await bench.start(0b111, loopback=True)


async def send(bench, msg):
    data = msg["data"]
    await bench.send(0, [msg["addr"] | (len(data) << 8), *data])
    while not (await bench.flags() & DONE):
        await bench.run(100)
    await bench.flag_clr(DONE)
