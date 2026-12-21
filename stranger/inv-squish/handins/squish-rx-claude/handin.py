"""squish-rx hand-in: receive SQUISH on ui_in[0] (DATA).

Firmware (all decoding on chip):
  build_table.pasm  engine 1, once in setup(): writes the spacing table T1
                    into packet RAM words 0..177 (via the MAC).
  rx.pasm           engine 0: times every flip, classifies it through T1,
                    checks the SQUISH rules, assembles bytes; RX DMA
                    channel 0 stores its words in packet RAM from word 256.
RX words: 0..255 data byte, 0xFFFF end of a good message, 0xFFFE end of a
message with an error. The host only reads the words back and groups them.
"""
import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_CTRL, A_DMA0_ADDR, A_MAC_CTRL, A_RAM_ADDR, A_RAM_DATA

HERE = os.path.dirname(os.path.abspath(__file__))
RING = 256          # first packet-RAM word of the received stream
RING_LEN = 760      # words 256..1015: never wraps into the table


async def setup(bench):
    await bench.flag_clr(0xFF)
    # 1. engine 1 builds the table (it owns the MAC while it does)
    build = assemble_file(os.path.join(HERE, "build_table.pasm"))
    await bench.setup(1, build, 0, EngineConfig(pull_thresh=9))
    await bench.write(A_MAC_CTRL, 1 | 4)
    await bench.start(1 << 1)
    await bench.run(3000)                       # the build takes about 700 clocks
    await bench.write(A_CTRL, 0)                # stop engine 1
    # 2. engine 0 receives; it owns the MAC for table reads
    await bench.write(A_MAC_CTRL, 0 | 4)
    rx = assemble_file(os.path.join(HERE, "rx.pasm"))
    await bench.setup(0, rx, 0, EngineConfig(in_base=8, pull_thresh=9, timeout=90))
    await bench.dma_wide(0, RING, RING_LEN, rx=True)
    await bench.start(1 << 0)
    await bench.run(100)


async def receive(bench, info):
    # let the whole signal play, plus the end-of-message timeouts
    await bench.run(info["clocks"] + 2000)
    end = (await bench.read(A_DMA0_ADDR, pop=False)) & 1023
    n = end - RING
    words = []
    if n > 0:
        await bench.write(A_RAM_ADDR, RING)
        for _ in range(n):
            words.append(await bench.read(A_RAM_DATA))
    msgs, cur = [], []
    for w in words:
        if w == 0xFFFF:             # firmware: good message
            msgs.append(cur)
            cur = []
        elif w == 0xFFFE:           # firmware: message with an error
            cur = []
        else:
            cur.append(w & 0xFF)
    return msgs
