"""Queue raw SWL-4 messages in packet RAM and transmit them in one DMA run."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_PIN_OE, A_RAM_ADDR, A_RAM_DATA


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "swl4.pasm"))
    cfg = EngineConfig(clkdiv=0, set_base=0, set_count=1, out_base=1, out_count=3,
                       pull_thresh=8, crc_out=True, crc_poly=0x0100)
    await bench.setup(0, program, 0, cfg)
    await bench.write(A_RAM_ADDR, 0)
    await bench.write(A_PIN_OE, 0x0F)  # All four output latches reset low.
    await bench.start(1)


async def send(bench, msg):
    # RAM_DATA advances RAM_ADDR. Each record is the list length and its bytes.
    await bench.write(A_RAM_DATA, len(msg))
    for byte in msg:
        await bench.write(A_RAM_DATA, byte)


async def finish(bench):
    count = await bench.read(A_RAM_ADDR)
    if count:
        await bench.dma_wide(0, 0, count)
        await bench.drain(0, 1)  # Firmware acknowledges after returning to idle.
