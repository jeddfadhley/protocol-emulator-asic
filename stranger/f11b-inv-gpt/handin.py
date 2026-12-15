"""Feed raw message values to the SKEW-PAIR firmware."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_PIN_OE, A_PIN_SET


_HERE = os.path.dirname(os.path.abspath(__file__))


async def setup(bench):
    bits = assemble_file(os.path.join(_HERE, "bits.pasm"))
    wires = assemble_file(os.path.join(_HERE, "wires.pasm"))
    await bench.setup(0, bits, 0, EngineConfig(crc_out=True, crc_poly=0x3100))
    await bench.setup(1, wires, 0, EngineConfig(clkdiv=9, set_count=2, out_count=2))
    await bench.write(A_PIN_SET, 3)
    await bench.write(A_PIN_OE, 3)
    await bench.start(0b11)


async def send(bench, msg):
    data = msg["data"]
    await bench.ram_write(0, [len(data), *data])
    await bench.dma(0, 0, len(data) + 1)
    # Reuse the RAM only after the firmware acknowledges the message.
    await bench.drain(0, 1)
