"""Seesaw (f18b) receiver hand-in.

The firmware (seesaw_rx.pasm, engine 0) finds the edges, times every run,
counts pulses into octal digits, groups 4 digits into each 12-bit value,
computes and checks the mod-61 check digits and the message structure, and
pushes, per message, its values followed by an end word: 0xFFFF for a good
message, 0xFFFE for one the firmware rejected. A value word carries
the firmware's group marker above its 12 bits (0x8000 | value, or 0x9000 |
value for a message's first value); the host masks it off. RX DMA channel 0 moves the
pushed words into the packet RAM. The host only waits for the signal to end,
reads how far the DMA got, reads those words and splits them at the end
words (keeping the messages the firmware marked good).
"""
import os

from pemu.asm import assemble_file
from pemu.host import EngineConfig, config_writes, load_writes, ctrl
from pemu.model import (A_CTRL, A_DMA0_ADDR, A_DMA0_COUNT, A_FLAG_CLR, A_MAC_CTRL, A_RAM_ADDR,
                        A_RAM_DATA)

HERE = os.path.dirname(os.path.abspath(__file__))

# Q-run length (samples) at which the quiet after a pulse is a message gap
# is set by the engine's WAIT TIMEOUT: the gap WAIT starts 24 ticks after
# the fall (see seesaw_rx.src). Calibrated on the model: a quiet of 599
# samples is a space error, 600 ends the message.
TIMEOUT = 573
# Engine 1 (glitch_watch.pasm) flags a change that follows the previous one
# within 25..27 samples (depending on its path); 22 keeps every run of 28 or
# more unflagged on every path (checked on the model).
WATCH_TIMEOUT = 22

RING = 576          # first packet-RAM word of the DMA ring
RING_WORDS = 448    # up to word 1023
GOOD, BAD = 0xFFFF, 0xFFFE


def tables():
    t = [8 * (i % 61) for i in range(8 * 61)]                       # 0..487
    r = [8 * (4 * k % 61) if k <= 60 else 0xFFFF for k in range(64)]  # 512..575
    return t, r


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "seesaw_rx.pasm"))
    cfg = EngineConfig(clkdiv=0, in_base=8, jmp_pin=9, timeout=TIMEOUT)
    await bench.apply(load_writes(0, prog, 0))
    await bench.apply(config_writes(0, prog, 0, cfg))
    watch = assemble_file(os.path.join(HERE, "glitch_watch.pasm"))
    await bench.apply(load_writes(1, watch, 0))
    await bench.apply(config_writes(1, watch, 0, EngineConfig(clkdiv=0, in_base=8, jmp_pin=9,
                                                               timeout=WATCH_TIMEOUT)))
    t, r = tables()
    await bench.write(A_RAM_ADDR, 0)
    for w in t:
        await bench.write(A_RAM_DATA, w)
    await bench.write(A_RAM_ADDR, 512)
    for w in r:
        await bench.write(A_RAM_DATA, w)
    await bench.write(A_MAC_CTRL, 1 << 2)            # MAC on, owner engine 0
    await bench.write(A_DMA0_ADDR, RING | 1 << 15)   # RX: FIFO to RAM
    await bench.write(A_DMA0_COUNT, RING_WORDS)
    await bench.write(A_FLAG_CLR, 0xFF)
    await bench.write(A_CTRL, ctrl(enable=3, restart=3))


def split(words):
    msgs, cur = [], []
    for w in words:
        if w == GOOD:
            msgs.append(cur)
            cur = []
        elif w == BAD:
            cur = []
        elif w >> 13 == 4:          # a value word: 0x8000 or 0x9000 marker over 12 value bits
            cur.append(w & 0x0FFF)
    return msgs


async def receive(bench, info):
    # The last message ends 600 samples into the final quiet; the firmware
    # needs < 100 more clocks to push its end word. Wait past the signal.
    await bench.run(info["clocks"] + 4000)
    n = ((await bench.read(A_DMA0_ADDR, pop=False)) & 0x3FF) - RING
    if n <= 0:
        return []
    words = await bench.ram_read(RING, n)
    return split(words)
