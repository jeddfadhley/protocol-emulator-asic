"""SKEW-PAIR transmitter. The FIFO carries N followed by N byte values."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_PIN_OE, A_PIN_SET

HERE = os.path.dirname(os.path.abspath(__file__))


async def setup(bench):
    bits = assemble_file(os.path.join(HERE, "bits.pasm"))
    wires = assemble_file(os.path.join(HERE, "wires.pasm"))
    await bench.setup(0, bits, 0, EngineConfig())
    await bench.setup(1, wires, 0, EngineConfig(
        clkdiv=3, set_count=2, out_count=2, out_right=True))
    await bench.write(A_PIN_SET, 3)
    await bench.write(A_PIN_OE, 3)
    await bench.start(3)


async def send(bench, msg):
    data = msg["data"]
    await bench.send(0, [len(data), *data])
    # The wire engine pushes one completion after the final rising pair.
    await bench.drain(1, 1)
