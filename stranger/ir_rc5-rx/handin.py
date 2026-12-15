"""RC-5 extended (RC-5X) receiver hand-in for Chronium.

The firmware (rc5_rx.pasm, engine 0) finds the edges, times the runs,
decodes the bi-phase bits and assembles one 13-bit word per frame:
[12] command bit 6, [11] toggle, [10:6] address, [5:0] command bits 5..0.
RX DMA channel 0 copies every word into packet RAM (a ring at words
0-127), so the host never has to keep up with the FIFO. After the signal
the host reads how many words arrived and splits each into its fields.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, load_writes
from pemu.host import start_writes
from pemu.model import A_DMA0, A_RAM_ADDR, A_RAM_DATA, dma_word

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
CLKDIV = 49            # 1 tick = 50 clocks = 1 us at 50 MHz
THRESH_US = 1300       # short run <= 1162 us, long run >= 1450 us
IDLE_US = 3000         # wait timeout: 3 ms without an edge = idle


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "rc5_rx.pasm"))
    cfg = EngineConfig(clkdiv=CLKDIV, in_base=8, jmp_pin=8, set_base=0, set_count=0,
                       out_count=1, pull_thresh=12, push_thresh=16,
                       timeout=IDLE_US, x=1, y=THRESH_US)
    await bench.apply(load_writes(ENGINE, prog) + config_writes(ENGINE, prog, 0, cfg))
    await bench.write(A_DMA0, dma_word(0, 255, rx=True))   # RX ring, forever
    await bench.apply(start_writes(1 << ENGINE))
    # the program starts in its idle wait with X = 1 (idle seen); still,
    # let it see 5 ms of the idle line before the signal can start
    await bench.run(250_000)


def split(w):
    return {"address": (w >> 6) & 31,
            "command": ((w >> 12) & 1) << 6 | (w & 63),
            "toggle": (w >> 11) & 1}


async def receive(bench, info):
    await bench.run(info["clocks"] + 200_000)      # signal, then 4 ms
    n = (await bench.read(A_DMA0, pop=False)) & 127    # words written so far
    await bench.write(A_RAM_ADDR, 0)
    words = [await bench.read(A_RAM_DATA) for _ in range(n)]
    return [split(w) for w in words]
