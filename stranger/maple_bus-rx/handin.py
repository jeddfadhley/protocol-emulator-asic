"""Maple bus monitor hand-in for Chronium (receive round).

The firmware (maple_rx.pasm, engine 0) finds the edges, recovers the bits,
counts the frame from its length byte and pushes 16-bit words; RX DMA
channel 0 copies them into the packet RAM as a ring (words 0-1023). The host
only follows the DMA address, reads the words in order and joins them into
the message fields (byte order, shifts, masks).
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, load_writes
from pemu.model import A_CTRL, A_DMA0_ADDR, A_DMA0_COUNT, A_RAM_ADDR, A_RAM_DATA

HERE = os.path.dirname(os.path.abspath(__file__))
RING = 1024
POLL_CLOCKS = 2000          # host polls the DMA address at most this often


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "maple_rx.pasm"))
    cfg = EngineConfig(clkdiv=0, in_base=9, jmp_pin=9, autopush=True,
                       push_thresh=16, pull_thresh=16)
    await bench.apply(load_writes(0, prog) + config_writes(0, prog, 0, cfg))
    await bench.write(A_DMA0_ADDR, 0 | 1 << 15)     # RX, from word 0
    await bench.write(A_DMA0_COUNT, 0x7FF)          # forever: ring buffer
    await bench.write(A_RAM_ADDR, 0)                # host read pointer
    await bench.write(A_CTRL, 1 | 1 << 4)           # enable + restart engine 0
    await bench.run(64)


def _swap(w):
    return (w >> 8) | (w & 0xFF) << 8


def _parse(words, k, out):
    """Split the word stream into messages; returns how many words used."""
    i = 0
    while len(out) < k and len(words) - i >= 2:
        n = words[i] >> 8
        if len(words) - i < 2 + 2 * n:
            break
        h0, h1 = words[i], words[i + 1]
        data = []
        for j in range(n):
            a, b = words[i + 2 + 2 * j], words[i + 3 + 2 * j]
            data.append(_swap(a) | _swap(b) << 16)
        out.append({"command": h1 & 0xFF, "recipient": h1 >> 8,
                    "sender": h0 & 0xFF, "data": data})
        i += 2 + 2 * n
    return i


async def receive(bench, info):
    k = info["messages"]
    t_end = bench.cycles + info["clocks"] + 200_000
    msgs, words, have = [], [], 0          # have: words taken from the ring
    burst = getattr(bench, "read_burst", None)
    while len(msgs) < k and bench.cycles < t_end:
        t0 = bench.cycles
        addr = (await bench.read(A_DMA0_ADDR, pop=False)) & (RING - 1)
        new = (addr - have) % RING
        if new:
            if burst:
                got = list(await burst(A_RAM_DATA, new))
            else:
                got = [await bench.read(A_RAM_DATA) for _ in range(new)]
            words += [w & 0xFFFF for w in got]
            have = addr
            used = _parse(words, k, msgs)
            words = words[used:]
        if len(msgs) < k:
            left = POLL_CLOCKS - (bench.cycles - t0)
            if left > 0:
                await bench.run(left)
    return msgs
