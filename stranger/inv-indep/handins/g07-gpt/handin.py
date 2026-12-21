"""Crosshatch transmitter. Each FIFO word contains one unmodified tile."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_MAC_CTRL, A_PIN_OE, A_PIN_OUT

HERE = os.path.dirname(os.path.abspath(__file__))


async def setup(bench):
    program = assemble_file(os.path.join(HERE, "crosshatch.pasm"))
    cfg = EngineConfig(
        clkdiv=4,                     # 100 ns per tick
        set_base=0, set_count=1,      # SET writes CLK
        out_base=1, out_count=1,      # MOV and OUT write DATA
        crc_in=True, crc_poly=0x8000,
    )
    await bench.setup(0, program, 0, cfg)
    await bench.write(A_MAC_CTRL, 4)  # engine 0 owns the packet RAM port
    await bench.write(A_PIN_OUT, 0)
    await bench.write(A_PIN_OE, 3)
    await bench.start(1)


async def send(bench, msg):
    a, b, c, d = msg
    await bench.send(0, [(a << 12) | (b << 8) | (c << 4) | d])
