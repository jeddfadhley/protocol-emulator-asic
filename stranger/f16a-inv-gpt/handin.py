"""TESSERA-1 transmitter. Engine 0 supplies bits to engine 1 over event flags."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_PIN_CLR, A_PIN_OE


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    bits = assemble_file(os.path.join(here, "bits.pasm"))
    line = assemble_file(os.path.join(here, "line.pasm"))
    await bench.setup(0, bits, 0, EngineConfig(crc_out=True, crc_poly=0x9A70))
    await bench.setup(1, line, 0, EngineConfig(clkdiv=4, set_base=0, set_count=1))
    await bench.write(A_PIN_CLR, 1)
    await bench.write(A_PIN_OE, 1)
    await bench.start(0b11)


async def send(bench, msg):
    data = msg["data"]
    words = [msg["chan"], len(data), *data]
    await bench.ram_write(0, words)
    await bench.dma(0, 0, len(words))
    # Reuse packet RAM once all words have been fetched, even if some
    # are still queued in the FIFO. Only the engines pace the wire.
    while (await bench.dma_state(0))[1]:
        await bench.run(64)
