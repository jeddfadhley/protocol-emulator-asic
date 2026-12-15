"""Microwire receiver (listener on CS/SK/DI) for Chronium.

Firmware (mw_rx.pasm, engine 0) finds CS frames, hunts the start bit, samples
DI at every rising SK edge and packs the message bits into words (a sentinel
1 then up to 15 bits; bit 15 clear marks a message's last word). RX DMA
channel 0 moves the words into a 1,024-word packet-RAM ring, so the slow SPI
host never has to empty the 4-word FIFO in time. The host only follows the
ring and joins the words' bit fields into the message strings.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes

HERE = os.path.dirname(os.path.abspath(__file__))

A_CTRL = 0x60
A_RAM_ADDR = 0x68
A_RAM_DATA = 0x69
A_DMA0_ADDR = 0x72
A_DMA0_COUNT = 0x73
RING = 1024
CS_PIN, SK_PIN, DI_PIN = 8, 9, 10


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "mw_rx.pasm"))
    cfg = EngineConfig(clkdiv=0, in_base=DI_PIN, jmp_pin=CS_PIN, out_count=1,
                       autopush=False, push_thresh=16)
    await bench.apply(load_writes(0, prog) + config_writes(0, prog, 0, cfg))
    await bench.write(A_DMA0_ADDR, 0 | 1 << 15)      # RX, start at word 0
    await bench.write(A_DMA0_COUNT, 0x7FF)           # forever: a 1,024-word ring
    await bench.write(A_RAM_ADDR, 0)                 # host read pointer
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))
    bench._mw_rd = 0


def _word_bits(w):
    """The message bits a word carries, and whether it ends the message."""
    if w & 0x8000:
        return format(w & 0x7FFF, "015b"), False
    n = w.bit_length() - 1                           # bits below the sentinel
    if n < 0:
        return "", True                              # (cannot happen)
    return (format(w & ((1 << n) - 1), f"0{n}b") if n else ""), True


async def receive(bench, info):
    k = info["messages"]
    total = info["clocks"]
    rd = getattr(bench, "_mw_rd", 0)
    msgs, cur = [], ""
    # Poll the DMA write pointer often enough not to lose the ring (1,024 words
    # take well over 200,000 clocks at the fastest SK) and rarely enough to stay
    # inside the read budget (at least 17 k + 64 polls are free).
    interval = min(150_000, max(2_000, total // (8 * k + 32)))
    start = bench.cycles
    end = start + total + 1_500_000
    while len(msgs) < k and bench.cycles < end:
        await bench.run(interval)
        wr = (await bench.read(A_DMA0_ADDR, pop=False)) & (RING - 1)
        while rd != wr:
            w = await bench.read(A_RAM_DATA)
            rd = (rd + 1) % RING
            bits, last = _word_bits(w)
            cur += bits
            if last:
                if cur:
                    msgs.append(cur)
                cur = ""
    bench._mw_rd = rd
    return msgs[:k] if len(msgs) >= k else msgs
