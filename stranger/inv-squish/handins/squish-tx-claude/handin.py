"""SQUISH sender hand-in (TASK.md). The firmware (squish_tx.pasm) makes all
the signalling: reference symbol, +-1 unit per bit, snaps after walls, the
closing flip and the idle gap. The host only copies the message's values
(its byte count N and its bytes, unchanged) into the packet RAM and starts
DMA channel 0, which feeds them to engine 0's TX FIFO at wire speed."""
import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_PIN_OE, A_PIN_OUT, R_STATUS, engine_base

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
DATA_PIN = 0          # wire 0 = uio[0]
IDLE_PC = 1           # the `pull` at `idle` in squish_tx.pasm


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "squish_tx.pasm"))
    cfg = EngineConfig(clkdiv=0, out_base=DATA_PIN, out_count=1)
    await bench.setup(ENGINE, prog, 0, cfg)
    await bench.write(A_PIN_OUT, 0)                 # DATA idles at 0 ...
    await bench.write(A_PIN_OE, 1 << DATA_PIN)      # ... driven from here on
    await bench.start(1 << ENGINE)
    await bench.run(20)


async def _dma_done(bench):
    while True:
        _, count = await bench.dma_state(0)
        if count == 0:
            return
        await bench.run(50)


async def send(bench, msg):
    # wait (reads only) until the previous message has left the RAM
    await _dma_done(bench)
    words = [len(msg)] + [int(b) & 0xFF for b in msg]
    await bench.ram_write(0, words)                 # 1 + (N + 1) writes
    await bench.dma(0, 0, len(words))               # 1 write: total N + 3


async def finish(bench):
    # no writes: wait until the last message, closing flip and gap are done
    await _dma_done(bench)
    while True:
        s = await bench.read(engine_base(ENGINE) + R_STATUS, pop=False)
        pc = (s & 31) | (s >> 15) << 5
        if (s >> 5) & 7 == 0 and (s >> 11) & 1 and pc == IDLE_PC:
            return
        await bench.run(100)
