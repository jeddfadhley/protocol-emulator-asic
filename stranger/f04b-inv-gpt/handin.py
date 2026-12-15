"""Send TURNSTILE messages using the framing and quadrature engines."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_PIN_OE, A_PIN_SET


_HERE = os.path.dirname(os.path.abspath(__file__))


async def setup(bench):
    frame = assemble_file(os.path.join(_HERE, "frame.pasm"))
    step = assemble_file(os.path.join(_HERE, "step.pasm"))
    await bench.setup(0, frame, 0, EngineConfig(out_right=True, pull_thresh=8))
    await bench.setup(1, step, 0, EngineConfig(set_base=0, set_count=2))
    await bench.write(A_PIN_SET, 3)
    await bench.write(A_PIN_OE, 3)
    await bench.start(0b11)


async def send(bench, msg):
    data = msg["data"]
    words = [msg["addr"], len(data), *data]
    await bench.ram_write(0, words)
    await bench.dma(0, 0, len(words))
    # Reuse the RAM only after the firmware reports a parked frame.
    await bench.drain(0, 1)
