"""SEESAW (f17a) receiver hand-in.

Engine 0 runs seesaw_rx.pasm: it times every LOW and HIGH run, classifies
each cell from H/L, packs the bit pairs into bytes, checks CHECK with the
CRC unit and, at each GAP, pushes the message's bytes (CHECK last) and a
status word (0xFFFF good, 0xFFFE error). RX DMA channel 0 moves the words
to packet RAM, so the host reads nothing until the signal has ended.

The host only collects the words and splits them into messages at the
status words, dropping the CHECK byte (the last byte of each message).
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes
from pemu.model import A_CTRL, A_DMA0_ADDR

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
GOOD, BAD = 0xFFFF, 0xFFFE


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "seesaw_rx.pasm"))
    cfg = EngineConfig(
        clkdiv=0,
        in_base=8,                 # pin 8 = ui_in[0] = LINE
        autopush=True, push_thresh=9,   # a leading 0 + 8 data bits per byte
        pull_thresh=8,             # OSR count 8 = 4 cells = one byte
        out_right=True,            # OSR bit 0 stays 1 while cells are counted
        crc_in=True, crc_out=True,
        crc_poly=0x0100,           # CRC[15:8]: c = rotl8(c) ^ bit
        crc_init=0xA500,
        timeout=984,               # a LOW run of >= 1000 samples traps: GAP
    )
    await bench.apply(load_writes(ENGINE, prog, 0))
    await bench.apply(config_writes(ENGINE, prog, 0, cfg))
    await bench.dma_wide(ENGINE, 0, 0x7FF, rx=True)     # RX FIFO -> RAM from word 0
    await bench.write(A_CTRL, ctrl(enable=1 << ENGINE, restart=1 << ENGINE))
    await bench.run(100)


async def receive(bench, info):
    # Let the whole signal play; the last GAP traps ~1000 clocks after the
    # last fall, which is inside the signal (it ends with a LOW of >= 1000).
    await bench.run(info["clocks"] + 4000)
    n = (await bench.read(A_DMA0_ADDR, pop=False)) & 0x3FF
    words = await bench.ram_read(0, n) if n else []
    msgs, cur = [], []
    for w in words:
        if w in (GOOD, BAD):
            if w == BAD or len(cur) < 2:
                raise ValueError("SEESAW receiver reported an error (capture invalid)")
            msgs.append(cur[:-1])          # drop the CHECK byte
            cur = []
        else:
            cur.append(w & 0xFF)
    return msgs
