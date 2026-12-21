"""Feed SQUISH messages to engine 0 via packet RAM and TX DMA."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_PIN_OE


HERE = os.path.dirname(os.path.abspath(__file__))


async def setup(bench):
    program = assemble_file(os.path.join(HERE, "squish.pasm"))
    cfg = EngineConfig(clkdiv=0, in_base=0, out_base=0, out_count=1,
                       out_right=False, pull_thresh=16)
    await bench.setup(0, program, 0, cfg)
    # Pin 0 starts low. Loopback lets MOV read the level it last drove.
    await bench.write(A_PIN_OE, 1)
    await bench.start(1, loopback=True)


async def send(bench, msg):
    words = [len(msg), *msg]
    await bench.ram_write(0, words)
    await bench.dma(0, 0, len(words))
    # Firmware acknowledges after the closing edge and idle interval.
    await bench.drain(0, 1)
