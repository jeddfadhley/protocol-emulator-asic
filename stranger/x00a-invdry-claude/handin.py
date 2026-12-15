"""TRIRUN sender (task x00a) on Chronium engine 0.

The firmware (trirun_tx.pasm) makes all of the protocol: SYNC, the bytes to
octal digits (with zero padding), the trits as run lengths, the check digits
C1/C2, END and the inter-frame gap. The host only puts the message's bytes in
the packet RAM (one byte per word, in bits 15..8) and starts DMA channel 0:
1 + n + 1 writes for n bytes (limit n + 4).
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes
from pemu.model import A_CTRL, A_DMA0, A_PC0, A_PIN_OE, A_PIN_OUT, A_RAM_ADDR, A_RAM_DATA, dma_word

HERE = os.path.dirname(os.path.abspath(__file__))
PROG = assemble_file(os.path.join(HERE, "trirun_tx.pasm"))
IDLE_PC = PROG.labels["idle"]          # the engine waits here (pull block) between frames
RAM_BASE = 0


async def _wait_idle(bench):
    """Poll (reads only) until engine 0 is stalled at its idle pull."""
    while True:
        if await bench.read(A_PC0, pop=False) == IDLE_PC:
            return
        await bench.run(200)


async def setup(bench):
    cfg = EngineConfig(clkdiv=0, set_base=0, set_count=1, pull_thresh=8)
    await bench.write(A_PIN_OUT, 0)
    await bench.write(A_PIN_OE, 1)            # wire 0 driven, low (idle)
    await bench.apply(load_writes(0, PROG, 0))
    await bench.apply(config_writes(0, PROG, 0, cfg))
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))
    await bench.run(10)
    await _wait_idle(bench)


async def send(bench, msg):
    data = [int(b) & 0xFF for b in msg]
    await _wait_idle(bench)                   # previous frame and its gap are done
    await bench.write(A_RAM_ADDR, RAM_BASE)
    for b in data:
        await bench.write(A_RAM_DATA, b << 8)
    await bench.write(A_DMA0, dma_word(RAM_BASE, len(data), False))
    # wait (reads only) until the engine has taken the first byte, so the next
    # send() cannot mistake this message's start for an idle engine
    while await bench.read(A_PC0, pop=False) == IDLE_PC:
        await bench.run(5)


async def finish(bench):
    await bench.run(200)
    await _wait_idle(bench)
