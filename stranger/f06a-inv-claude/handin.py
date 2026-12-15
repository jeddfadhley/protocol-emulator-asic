"""TALLY (f06a) receiver hand-in.

Engine 0 (tally_e0.pasm) times the CLK edges, checks the windows, counts the
pulses of each burst and samples DAT; it posts each burst, boundary or
timing error to engine 1 through the event flags. Engine 1 (tally_e1.pasm)
checks the framing, assembles the bytes, checks padding, K and the check
byte, and pushes words that DMA channel 1 writes to packet RAM:
    0x00bb  a message byte (the check byte is never pushed)
    0x8000  the bytes since the last marker form an accepted message
    0x4000  the bytes since the last marker belong to a rejected group
The host only waits, reads the words and groups them into messages.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, load_writes
from pemu.host import ext_writes, start_writes
from pemu.model import R_CRC

HERE = os.path.dirname(os.path.abspath(__file__))

A_FLAG_CLR = 0x6D
A_RAM_ADDR = 0x68
A_RAM_DATA = 0x69
A_DMA1_ADDR = 0x74
A_DMA1_COUNT = 0x75

E0_CFG = dict(clkdiv=0, in_base=9, jmp_pin=8, timeout=50,
              crc_init=0xFFDA,          # V = -38:  D - 2 + V = D - 40
              crc_init_x=0xFF62,        # H = -158: D - 2 + H = D - 160
              x=81, y=0)
E1_CFG = dict(clkdiv=0, crc_out=True, crc_poly=0x0100, crc_init=0, x=0, y=0)


def _programs():
    p0 = assemble_file(os.path.join(HERE, "tally_e0.pasm"))
    p1 = assemble_file(os.path.join(HERE, "tally_e1.pasm"))
    # engine 1 returns from byte_done with `mov pc, y`; its .defines must
    # name the return labels
    for k in ("R2", "R1", "R0"):
        assert p1.defines[k] == p1.labels[k.lower()], k
    return p0, p1


async def setup(bench):
    p0, p1 = _programs()
    writes = []
    writes += load_writes(0, p0, 0) + config_writes(0, p0, 0, EngineConfig(**E0_CFG))
    writes += load_writes(1, p1, 0) + config_writes(1, p1, 0, EngineConfig(**E1_CFG))
    writes += ext_writes(1, {R_CRC: 0})                 # engine 1's H (K) = 0
    writes += [(A_FLAG_CLR, 0xFF),
               (A_DMA1_ADDR, 0 | 1 << 15),                # channel 1: RX, from word 0
               (A_DMA1_COUNT, 0x7FF)]                     # ... as a ring, forever
    writes += start_writes(0b11)                          # restart 0 and 1 together
    for a, v in writes:
        await bench.write(a, v)


async def receive(bench, info):
    # Let the whole signal play, plus the 600-clock boundary after the last
    # burst and engine 1's last words.
    await bench.run(info["clocks"] + 4000)
    n = (await bench.read(A_DMA1_ADDR, pop=False)) & 0x3FF
    words = []
    if n:
        await bench.write(A_RAM_ADDR, 0)
        for _ in range(n):
            words.append(await bench.read(A_RAM_DATA))
    msgs, cur = [], []
    for w in words:
        if w & 0x8000:
            msgs.append(cur)
            cur = []
        elif w & 0x4000:
            cur = []
        else:
            cur.append(w & 0xFF)
    return msgs
