"""SDA 2506-5 bus monitor hand-in (receive round).

The firmware (sda2506_rx.pasm, engine 0) finds the CLK/CE# edges, takes the
bits and pushes two words per command; RX DMA channel 0 writes them into the
packet RAM as a ring (words 0-1023), so the host never has to empty the FIFO
quickly. The host only follows the DMA address, reads the words and splits
them into the message's fields.
"""
import os

from pemu import EngineConfig, assemble_file
from pemu.host import config_writes, load_writes
from pemu.model import A_CTRL, A_DMA0_ADDR, A_DMA0_COUNT, A_RAM_ADDR, A_RAM_DATA

HERE = os.path.dirname(os.path.abspath(__file__))
RING = 1024
POLL = 200_000          # clocks between looks at the DMA address


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "sda2506_rx.pasm"))
    cfg = EngineConfig(clkdiv=0, in_base=9, jmp_pin=10, in_right=True,
                       autopush=False, autopull=False, pull_thresh=8, push_thresh=16)
    await bench.apply(load_writes(0, prog) + config_writes(0, prog, 0, cfg))
    await bench.write(A_RAM_ADDR, 0)
    await bench.write(A_DMA0_ADDR, 0x8000 | 0)      # RX, from word 0
    await bench.write(A_DMA0_COUNT, 0x7FF)          # forever (ring)
    await bench.write(A_CTRL, 1 | 1 << 4)           # enable + restart engine 0
    await bench.run(200)


def _decode(w1, w2):
    addr = (w1 >> 8) & 0x7F
    if not (w1 >> 15) & 1:                          # C = 0: read
        return {"op": "read", "addr": addr, "data": (w2 >> 8) & 0xFF}
    if w2 & 1:                                      # DATA high at CE# fall
        return {"op": "erase", "addr": addr}
    return {"op": "write", "addr": addr, "data": w1 & 0xFF}


async def receive(bench, info):
    need = 2 * info["messages"]
    end = bench.cycles + info["clocks"] + 50_000
    words, rd = [], 0
    while len(words) < need:
        wr = (await bench.read(A_DMA0_ADDR, pop=False)) & (RING - 1)
        n = (wr - rd) % RING
        for _ in range(min(n, need - len(words))):
            words.append(await bench.read(A_RAM_DATA))
            rd = (rd + 1) % RING
        if len(words) >= need or bench.cycles > end:
            break
        await bench.run(min(POLL, max(end - bench.cycles, 1000)))
    return [_decode(words[i], words[i + 1]) for i in range(0, len(words) - 1, 2)]
