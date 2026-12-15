"""QUARUN receiver hand-in (task f04a).

Engine 0 runs quarun_rx.pasm: it times every run of DATA (ui_in[0], pin 8)
to the clock, classifies it, destuffs, assembles the bytes, counts the
symbols and checks the CRC-8, and pushes one word per received byte
(0x00..0xFF) followed by a trailer word per frame: 0xFFFF for a good frame,
0xFFFE for a frame with an error. The good trailer is pushed when the frame
closes; if the low run after it then ends before 600 samples, the firmware
pushes 0xFFFD, which withdraws that frame (it is an error). RX DMA channel 0
moves the words into packet RAM, so the host is not needed while the signal
plays.

The host waits for the signal to end, reads how many words DMA wrote, reads
them, and arranges them: the bytes before a 0xFFFF trailer are one message
plus its check byte (already checked by the firmware), which is dropped.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, load_writes
from pemu.model import A_DMA0_ADDR, A_MAC_CTRL

HERE = os.path.dirname(os.path.abspath(__file__))
TIMEOUT = 525          # gen_pasm.py: the idle wait starts 74 clocks into the low run; 74 + 525 = 599
RAM_BASE = 0
last_words = None      # the raw words of the last receive(), for debugging


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "quarun_rx.pasm"))
    cfg = EngineConfig(clkdiv=0, in_base=8, jmp_pin=8, autopush=True, push_thresh=8,
                       crc_in=True, crc_poly=0x2F00, crc_init=0, timeout=TIMEOUT)
    await bench.apply(load_writes(0, prog, 0))
    await bench.apply(config_writes(0, prog, 0, cfg))
    await bench.write(A_MAC_CTRL, 0x4)                 # MAC owner engine 0, enabled
    await bench.dma_wide(0, RAM_BASE, 0x7FF, rx=True)  # RX FIFO -> RAM, forever
    await bench.start(1)


async def receive(bench, info):
    global last_words
    await bench.run(info["clocks"] + 3000)
    end = (await bench.read(A_DMA0_ADDR, pop=False)) & 1023
    n = (end - RAM_BASE) & 1023
    words = await bench.ram_read(RAM_BASE, n) if n else []
    last_words = list(words)
    msgs, cur, just_good = [], [], False
    for w in words:
        if w == 0xFFFF:                                # good frame: bytes + check byte
            msgs.append(cur[:-1])
            cur, just_good = [], True
            continue
        if w == 0xFFFD and just_good:                  # that frame's idle was too short
            msgs.pop()
        if w >= 0x8000:
            cur = []                                   # frame with an error: dropped
        else:
            cur.append(w & 0xFF)
        just_good = False
    return msgs
