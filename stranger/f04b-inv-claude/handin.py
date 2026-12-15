"""TURNSTILE (f04b) sender hand-in.

The host only hands over the message's values: one word addr | len << 8,
then one word per data byte, written to the packet RAM and fed to engine 0's
TX FIFO by DMA channel 0. The firmware (turnstile_tx.pasm) builds the header
byte, the check byte, the bit stuffing, the opening/closing turns, parking,
the quadrature steps and all timing.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, load_writes
from pemu.model import (A_CTRL, A_DMA0, A_PC0, A_PIN_OE, A_PIN_OUT,
                        R_STATUS, dma_word, engine_base)
from pemu.host import ctrl

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
PULL_BLOCK = 0x80A0          # `pull block`
_prog = None
_idle_pc = None


def _dma_count(v):
    return (v >> 7) & 0xFF


async def setup(bench):
    global _prog, _idle_pc
    _prog = assemble_file(os.path.join(HERE, "turnstile_tx.pasm"))
    # the PC where the engine waits for the next message (page 1)
    _idle_pc = next(i for i in range(64, len(_prog.code)) if _prog.code[i] == PULL_BLOCK)
    # wires idle at (1,1), driven
    await bench.write(A_PIN_OUT, 0x0003)
    await bench.write(A_PIN_OE, 0x0003)
    cfg = EngineConfig(clkdiv=0, out_base=0, out_count=2, in_right=True,
                       out_right=True, pull_thresh=8, x=0x3333)
    await bench.apply(load_writes(ENGINE, _prog, 0) + config_writes(ENGINE, _prog, 0, cfg))
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))


async def _dma_idle(bench):
    while _dma_count(await bench.read(A_DMA0, pop=False)):
        await bench.run(50)


async def send(bench, msg):
    addr = int(msg["addr"])
    data = [int(d) for d in msg["data"]]
    words = [(addr & 0xFF) | (len(data) & 0xFF) << 8] + [d & 0xFF for d in data]
    await _dma_idle(bench)                  # RAM words 0.. free again (reads are free)
    await bench.ram_write(0, words)         # 1 + len(words) writes
    await bench.write(A_DMA0, dma_word(0, len(words), False))   # 1 write


async def finish(bench):
    """Wait (reads only) until the last frame is out and the engine is idle."""
    await _dma_idle(bench)
    base = engine_base(ENGINE)
    while True:
        st = await bench.read(base + R_STATUS, pop=False)
        pc = await bench.read(A_PC0, pop=False)
        if (st >> 5) & 7 == 0 and pc == _idle_pc and (st >> 11) & 1:
            return
        await bench.run(200)
