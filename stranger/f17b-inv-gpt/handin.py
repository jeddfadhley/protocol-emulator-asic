"""NOTCH transmitter on engine 0."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_PIN_CLR, A_PIN_OE


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "notch.pasm"))
    # SET drives both lines. MOV to pins and loopback reads use MARK only.
    cfg = EngineConfig(clkdiv=4, set_base=0, set_count=2,
                       out_base=1, out_count=1, in_base=1, jmp_pin=1,
                       pull_thresh=8)
    await bench.setup(0, program, 0, cfg)
    await bench.write(A_PIN_CLR, 3)
    await bench.write(A_PIN_OE, 3)
    await bench.start(1, loopback=True)


async def send(bench, msg):
    data = msg["data"]
    words = [len(data), msg["addr"], *data]
    await bench.ram_write(0, words)
    await bench.dma(0, 0, len(words))
    # The engine acknowledges after the gap. RAM is then free for reuse.
    await bench.drain(0, 1)
