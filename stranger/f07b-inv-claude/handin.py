"""SEESAW (f07b) receiver hand-in.

Firmware seesaw_rx.pasm on engine 0 does all the receiving: it finds the
edges on A (ui_in[0], pin 8) and B (ui_in[1], pin 9), counts the bursts,
turns them into digits, splits frames on silence (wait timeout), checks
the first burst wire, the end bursts, the length D and the CRC-8. It
pushes one word per byte of the frame (T as 0000TTTT, the data bytes, C)
and then a trailer: 0xFFFF for a good frame, 0xFFFE for a rejected one.
RX DMA channel 0 writes every word into the packet RAM as a ring.

The host only waits for the signal to end, reads the DMA address once,
reads the words back and arranges them: tag = first word, data = the
words between it and C, keeping frames whose trailer is 0xFFFF.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, load_writes
from pemu.model import A_DMA0_ADDR

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
TIMEOUT = 146          # stalled wait evaluations before a frame is over
GOOD, BAD = 0xFFFF, 0xFFFE


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "seesaw_rx.pasm"))
    cfg = EngineConfig(
        clkdiv=0,
        in_base=8,            # wait/pin index 0 = A, IN pins bit0 = A, bit1 = B
        jmp_pin=9,            # B
        out_right=True,       # OSR used as a scratch register, low bits first
        autopush=True, push_thresh=8,   # one word per byte
        crc_in=True, crc_poly=0x1D00,   # CRC-8 poly 0x1D, left-justified
        timeout=TIMEOUT,
    )
    await bench.apply(load_writes(ENGINE, prog, 0))
    await bench.apply(config_writes(ENGINE, prog, 0, cfg))
    await bench.dma_wide(ENGINE, 0, 0x7FF, rx=True)     # RX ring at word 0
    await bench.start(1 << ENGINE)
    await bench.run(100)


async def receive(bench, info):
    await bench.run(info["clocks"] + 4000)      # the signal, plus the last frame's timeout
    n = (await bench.read(A_DMA0_ADDR, pop=False)) & 1023
    words = await bench.ram_read(0, n) if n else []
    msgs, cur = [], []
    for w in words:
        if w == GOOD:
            if len(cur) >= 2:
                msgs.append({"tag": cur[0] & 15, "data": [v & 255 for v in cur[1:-1]]})
            cur = []
        elif w == BAD:
            cur = []
        else:
            cur.append(w)
    return msgs
