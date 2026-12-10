"""TLC5620 serial-interface receiver hand-in (receive round).

The firmware (tlc5620_rx.pasm, engine 0) does the receiving: it follows CLK,
samples DATA on every falling edge, and pushes one 16-bit word per LOAD
falling edge whose low 11 bits are A1 A0 RNG D7..D0. RX DMA channel 0 copies
the words into the packet RAM (ring over all 1,024 words), so the slow SPI
host port never has to keep up with the FIFO. The host only follows the DMA
address, reads the words and splits them into fields (shifts and masks).
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes
from pemu.model import A_CTRL, A_DMA0_ADDR, A_DMA0_COUNT, A_RAM_ADDR, A_RAM_DATA

HERE = os.path.dirname(os.path.abspath(__file__))
RING = 1024
POLL = 100_000          # clocks between DMA-address polls (ring fills in >> 600k)


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "tlc5620_rx.pasm"))
    cfg = EngineConfig(clkdiv=0, in_base=9, jmp_pin=10)
    await bench.apply(load_writes(0, prog) + config_writes(0, prog, 0, cfg))
    await bench.write(A_DMA0_ADDR, 0 | 1 << 15)      # RX, start at word 0
    await bench.write(A_DMA0_COUNT, 0x7FF)            # forever: ring of 1,024
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))


def _split(w):
    return {"dac": w >> 9 & 3, "rng": w >> 8 & 1, "value": w & 0xFF}


async def receive(bench, info):
    want = info["messages"]
    end = bench.cycles + info["clocks"] + 2_000      # margin after the last LOAD
    words, rd = [], 0
    while True:
        last = bench.cycles >= end
        if not last:
            await bench.run(min(POLL, end - bench.cycles))
        wr = (await bench.read(A_DMA0_ADDR, pop=False)) & (RING - 1)
        n = (wr - rd) % RING
        if n:
            await bench.write(A_RAM_ADDR, rd)
            for _ in range(n):
                words.append(await bench.read(A_RAM_DATA))
            rd = wr
        if last or len(words) >= want and bench.cycles >= end:
            break
    return [_split(w) for w in words]
