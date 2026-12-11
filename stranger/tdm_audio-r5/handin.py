"""TDM16 audio master transmitter on Chronium (engine 0, DMA channel 0).

The host only stores each message's samples (16-bit two's complement words,
slot order) in the packet RAM and starts DMA channel 0; the firmware
(tdm_tx.pasm) makes the bit clock, frame sync and data.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes
from pemu.model import A_CTRL, A_DMA0, A_PC0, A_RAM_ADDR, A_RAM_DATA, R_STATUS, dma_word, engine_base

HERE = os.path.dirname(os.path.abspath(__file__))
PROG = assemble_file(os.path.join(HERE, "tdm_tx.pasm"))
ENGINE = 0
BIT_PINS = 8      # BCLK = pin 8 (uo_out[0]), FS = pin 9 (uo_out[1])
DATA_PIN = 10     # uo_out[2]
LOOP_Y = 252      # bit loop runs Y + 1 = 253 bits (bits 1..253 of a frame)


def _idle_pcs():
    # words 0..3 of tdm_tx.pasm (origin 0): set, set, jmp pause, pull
    return set(range(0, 4))


async def setup(bench):
    cfg = EngineConfig(clkdiv=0, out_base=DATA_PIN, out_count=1, set_base=DATA_PIN, set_count=1,
                       side_base=BIT_PINS, autopull=True, pull_thresh=16, y=LOOP_Y)
    await bench.apply(load_writes(ENGINE, PROG, 0))
    await bench.apply(config_writes(ENGINE, PROG, 0, cfg))
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))


async def _dma_count(bench):
    v = await bench.read(A_DMA0, pop=False)
    return (v >> 7) & 255


async def _wait_dma_done(bench):
    # reads only: wait until channel 0 has handed every word of the previous
    # message to the TX FIFO, so its RAM can be reused.
    while await _dma_count(bench):
        await bench.run(16)


async def send(bench, msg):
    words = [s & 0xFFFF for frame in msg for s in frame]   # slot order, frame order
    assert 16 <= len(words) <= 96 and len(words) % 16 == 0
    await _wait_dma_done(bench)
    await bench.write(A_RAM_ADDR, 0)
    for w in words:
        await bench.write(A_RAM_DATA, w)
    await bench.write(A_DMA0, dma_word(0, len(words), False))


async def finish(bench):
    await _wait_dma_done(bench)
    while True:
        st = await bench.read(engine_base(ENGINE) + R_STATUS, pop=False)
        pc = await bench.read(A_PC0, pop=False)
        if (st >> 5) & 7 == 0 and pc in _idle_pcs():
            return
        await bench.run(16)
