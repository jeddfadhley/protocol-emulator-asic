"""TURNSTILE transmitter. Engine 0 consumes values, engine 1 drives A and B."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_PIN_OE, A_PIN_OUT


HERE = os.path.dirname(os.path.abspath(__file__))


async def setup(bench):
    frame = assemble_file(os.path.join(HERE, "frame.pasm"))
    step = assemble_file(os.path.join(HERE, "step.pasm"))
    await bench.setup(0, frame, 0, EngineConfig(in_right=True, out_right=True,
                                                pull_thresh=8))
    await bench.setup(1, step, 0, EngineConfig(set_count=2, out_right=True, y=3))
    await bench.write(A_PIN_OUT, 3)
    await bench.write(A_PIN_OE, 3)
    await bench.start(3)


async def send(bench, msg):
    data = bytes(msg["data"])
    words = [msg["addr"], len(data)]
    words.extend(int.from_bytes(data[i:i + 2], "little") for i in range(0, len(data), 2))
    await bench.send(0, words)
