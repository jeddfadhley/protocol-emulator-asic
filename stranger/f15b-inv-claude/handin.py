"""STAIRWALK sender (task f15b) for Chronium.

Engine 0 runs stairwalk_tx.pasm. Per message the host only places the
message's values in the packet RAM -- N, then the N data bytes, one per
word -- and starts DMA channel 0, which feeds the engine's TX FIFO. The
firmware makes every edge, the OPEN/CLOSE framing, the check byte K (with
the shared MAC) and the inter-message gap. Host writes per message:
RAM_ADDR + (N + 1) RAM words + DMA0 = N + 3 (limit N + 4).
"""
import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_MAC_CTRL, A_PIN_OE, A_PIN_OUT

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
RAM_BASE = 0
_pending = 0          # messages started whose "done" word was not yet popped


async def _wait_done(bench):
    global _pending
    while _pending:
        await bench.drain(ENGINE, 1, polls=1_000_000)   # reads only
        _pending -= 1


async def setup(bench):
    global _pending
    _pending = 0
    prog = assemble_file(os.path.join(HERE, "stairwalk_tx.pasm"))
    cfg = EngineConfig(clkdiv=0, out_base=0, out_count=2, set_base=0, set_count=2,
                       pull_thresh=16, y=2)
    # idle levels first (P = 0, Q = 1), data before output enable
    await bench.write(A_PIN_OUT, 0b10)
    await bench.write(A_PIN_OE, 0b11)
    await bench.write(A_MAC_CTRL, 4 | ENGINE)       # MAC: EN, owner engine 0
    await bench.setup(ENGINE, prog, 0, cfg)
    await bench.start(1 << ENGINE)
    await bench.run(10)


async def send(bench, msg):
    global _pending
    data = [int(b) & 0xFF for b in msg]
    await _wait_done(bench)                          # previous message fully out
    words = [len(data)] + data
    await bench.ram_write(RAM_BASE, words)           # 1 + N + 1 writes
    await bench.dma(ENGINE, RAM_BASE, len(words))    # 1 write
    _pending += 1


async def finish(bench):
    await _wait_done(bench)
