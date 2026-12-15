"""SWL-4 sender hand-in (task f08b).

The firmware (swl4_tx.pasm, engine 0) makes every pulse, width, data level,
the timing, the framing (2B+2 pulses, the gap) and the rotate-XOR check.
The host only gives each message's values: its byte count B and its bytes,
two per 16-bit word, through the packet RAM and DMA channel 0, so the engine
never waits for the host inside a message.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes
from pemu.model import A_CTRL, A_DMA0, A_PIN_OE, A_PIN_OUT, A_PC0, R_STATUS, dma_word, engine_base

HERE = os.path.dirname(os.path.abspath(__file__))
PROG = assemble_file(os.path.join(HERE, "swl4_tx.pasm"))
RAM_BASE = 0          # message words at packet RAM 0..8 (short-form DMA window)


def _cfg():
    return EngineConfig(
        clkdiv=0,
        out_base=1, out_count=3,      # D0..D2 on uio[1..3]
        set_base=0, set_count=1,      # STB on uio[0]
        autopull=True, pull_thresh=16,
        crc_in=True, crc_poly=0x0100, crc_init=0,
    )


async def setup(bench):
    await bench.write(A_PIN_OUT, 0)
    await bench.apply(load_writes(0, PROG, 0) + config_writes(0, PROG, 0, _cfg()))
    await bench.write(A_PIN_OE, 0x000F)               # uio[0..3] driven, all low
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))
    await bench.run(8)


async def _dma_idle(bench):
    while (await bench.read(A_DMA0, pop=False) >> 7) & 255:
        pass


async def send(bench, msg):
    data = [int(b) & 0xFF for b in msg]
    words = [len(data)]
    for i in range(0, len(data), 2):
        lo = data[i + 1] if i + 1 < len(data) else 0
        words.append(data[i] << 8 | lo)
    # the previous message's words must all have left the RAM (they are in
    # the TX FIFO, in order, ahead of these) before this one is written
    await _dma_idle(bench)
    await bench.ram_write(RAM_BASE, words)              # 1 + ceil(B/2) + 1 words
    await bench.write(A_DMA0, dma_word(RAM_BASE, len(words), False))  # 1 word


async def finish(bench):
    # wait (reads only) until the engine is back at its `pull` with nothing
    # queued: every message is out and the gap after the last has elapsed
    await _dma_idle(bench)
    while True:
        st = await bench.read(engine_base(0) + R_STATUS, pop=False)
        pc = await bench.read(A_PC0, pop=False)
        if pc == 0 and (st >> 5) & 7 == 0 and st >> 11 & 1:
            return
