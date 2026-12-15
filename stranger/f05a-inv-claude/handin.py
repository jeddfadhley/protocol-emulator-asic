"""GAPQUAD-251 sender hand-in (task f05a).

The firmware (gapquad.pasm, engine 0, CLKDIV 0) makes every edge, the start
pulse, the dibit coding, the idle gap and the check byte C = S mod 251.
The host only puts the message's bytes (one byte per word, unchanged) in the
packet RAM and starts DMA channel 0 with the byte count. Flow control: the
firmware pushes one RX word ("token") when it is ready for the next message
(once at start, then when it has taken the last data byte of a message);
send() waits for that token with reads only, so the RAM is never rewritten
while the DMA channel still needs it.
"""
import os

from pemu import EngineConfig, assemble_file
from pemu.host import config_writes, load_writes
from pemu.model import A_PIN_OE, A_PIN_SET

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
RAM_BASE = 0


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "gapquad.pasm"))
    cfg = EngineConfig(clkdiv=0, set_base=0, set_count=1, out_base=0, out_count=1,
                       pull_thresh=16, crc_init=251, x=0, y=0)
    # DATA idles high: value first, then drive (glitch-free enable, isa.md 1)
    await bench.write(A_PIN_SET, 1)
    await bench.write(A_PIN_OE, 1)
    await bench.apply(load_writes(ENGINE, prog, 0))
    await bench.apply(config_writes(ENGINE, prog, 0, cfg))
    await bench.start(1 << ENGINE)


async def _token(bench):
    while True:
        level = ((await bench.status(ENGINE)) >> 8) & 7
        if level:
            await bench.pop(ENGINE)
            return
        await bench.run(50)


async def send(bench, msg):
    data = [int(b) & 0xFF for b in msg]
    await _token(bench)                       # reads only
    await bench.ram_write(RAM_BASE, data)     # 1 + n writes
    await bench.dma(ENGINE, RAM_BASE, len(data))   # 1 write


async def finish(bench):
    await _token(bench)                       # last data byte taken
    await bench.run(2000)                     # check byte and the start of the idle gap
