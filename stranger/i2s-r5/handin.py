"""I2S (Philips) transmitter / clock master on Chronium, engine 0.

The firmware (i2s_tx.pasm) makes every SCK, WS and SD edge. The host only
splits each signed 32-bit sample into its two 16-bit halves (high half
first), puts a message's words into packet RAM and starts DMA channel 0,
which feeds engine 0's TX FIFO at wire speed.

Host words per message of n frames: RAM_ADDR + 4n data words + DMA0 = 4n + 2
(limit 8n + 4). Reads (polling) are free.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, load_writes, ctrl
from pemu.model import (A_CTRL, A_DMA0, A_PC0, A_PIN_CLR, A_PIN_OUT, R_STATUS,
                        dma_word, engine_base)

HERE = os.path.dirname(os.path.abspath(__file__))
ENG = 0
SCK, WS, SD = 8, 9, 10
REGION = (0, 64)            # double-buffered packet-RAM regions (32 words each needed)
STALL_PC = 3                # the wrap target: `out` of a left MSB

_state = {"k": 0}


async def _dma_busy(bench):
    v = await bench.read(A_DMA0, pop=False)
    return (v >> 7) & 255


async def _wait_dma_idle(bench):
    while await _dma_busy(bench):
        await bench.run(16)


async def setup(bench):
    _state["k"] = 0
    prog = assemble_file(os.path.join(HERE, "i2s_tx.pasm"))
    cfg = EngineConfig(clkdiv=0, out_base=SD, out_count=1, set_base=SD, set_count=0,
                       side_base=SCK, autopull=True, pull_thresh=16)
    await bench.write(A_CTRL, 0)                              # engine 0 stopped
    await bench.apply(load_writes(ENG, prog) + config_writes(ENG, prog, 0, cfg))
    await bench.write(A_PIN_CLR, (1 << SCK) | (1 << WS) | (1 << SD))   # idle low
    await bench.write(A_CTRL, ctrl(enable=1, restart=1, flush=1))
    await bench.run(4)


def _words(msg):
    out = []
    for left, right in msg:
        for s in (left, right):
            s &= 0xFFFFFFFF
            out += [s >> 16, s & 0xFFFF]
    return out


async def send(bench, msg):
    words = _words(msg)
    base = REGION[_state["k"] & 1]
    _state["k"] += 1
    # The region was last used two messages ago; its DMA finished before the
    # previous message's DMA was started, so it is free to overwrite now.
    await bench.ram_write(base, words)
    # Start this message only once the previous one is entirely in the
    # engine (DMA count 0): the FIFO then only runs dry at a message boundary.
    await _wait_dma_idle(bench)
    await bench.write(A_DMA0, dma_word(base, len(words), False))


async def finish(bench):
    await _wait_dma_idle(bench)
    b = engine_base(ENG)
    while True:
        st = await bench.read(b + R_STATUS, pop=False)
        pc = await bench.read(A_PC0, pop=False)
        tx_level = (st >> 5) & 7
        stalled = (st >> 11) & 1
        if tx_level == 0 and stalled and pc == STALL_PC:
            # stalled with an empty FIFO at the next left MSB: the last
            # message's final LSB period has had its rising and falling edge
            return
        await bench.run(16)
