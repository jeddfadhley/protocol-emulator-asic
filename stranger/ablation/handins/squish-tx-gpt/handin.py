"""Feed SQUISH messages to engine 0 as a byte count and big-endian words."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_PIN_OE


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "squish.pasm"))
    config = EngineConfig(clkdiv=0, in_base=0, out_base=0, out_count=1,
                          out_right=False, autopull=True, pull_thresh=16)
    await bench.setup(0, program, 0, config)
    await bench.write(A_PIN_OE, 1)  # Drive DATA at its reset level, low.
    await bench.start(1, loopback=True)


async def send(bench, msg):
    words = [len(msg)]
    for i in range(0, len(msg), 2):
        second = msg[i + 1] if i + 1 < len(msg) else 0
        words.append((msg[i] << 8) | second)
    await bench.send(0, words)
