"""TURNSTILE (f15a) receiver hand-in.

The firmware (turnstile_rx.pasm, engine 0) finds every edge, classifies its
interval (T/A/B), builds the 2-bit symbols into bytes, checks the check
byte K and the framing, and pushes one word per byte (byte << 8) and one end
word per message (1 = good, 3 = error). RX DMA channel 0 copies the words
into the packet RAM as they come, so the host does nothing while the signal
plays. Afterwards the host reads how far the DMA got, reads those words and
splits them into messages at the end words, dropping the check byte.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes
from pemu.model import A_CTRL, A_DMA0_ADDR, A_FLAG_CLR

HERE = os.path.dirname(os.path.abspath(__file__))
PIN_LINE = 8            # ui_in[0]
TIMEOUT = 340           # stalled wait ticks before "no more edges": end of message
END_OK, END_BAD = 0x0001, 0x0003


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "turnstile_rx.pasm"))
    cfg = EngineConfig(clkdiv=0, in_base=PIN_LINE, jmp_pin=PIN_LINE,
                       crc_in=True, crc_poly=0x0100, crc_init=0,
                       push_thresh=16, timeout=TIMEOUT)
    await bench.apply(load_writes(0, prog, 0))
    await bench.apply(config_writes(0, prog, 0, cfg))
    await bench.write(A_FLAG_CLR, 0xFF)
    await bench.dma_wide(0, 0, 0x7FF, rx=True)        # RX FIFO -> RAM from word 0, forever
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))
    await bench.run(100)


def split(words):
    msgs, cur = [], []
    for w in words:
        if w & 0xFF == 0:
            cur.append(w >> 8)
        else:
            if w == END_OK:
                msgs.append(cur[:-1])      # drop the check byte K (checked on chip)
            cur = []
    return msgs


async def receive(bench, info):
    # the firmware ends a message about 370 clocks after its last edge, and the
    # signal holds the line low at least 400 samples after it
    await bench.run(info["clocks"] + 2000)
    n = (await bench.read(A_DMA0_ADDR, pop=False)) & 0x3FF
    words = await bench.ram_read(0, n) if n else []
    return split(words)
