"""RUNTRIT receiver hand-in (task f03a).

The firmware (rx.pasm, engine 0) finds the runs, classifies every run with
the spec's exact windows, turns trit pairs into bits, assembles the bytes,
checks the CRC-8, the pad and the length, and pushes per frame:
    one word per byte of the frame (message bytes, then the CRC byte),
    then a trailer 0x8000 | nbytes  (nbytes = message bytes + 1),
or 0xFFFF on an error (and stops). RX DMA channel 0 writes these words to
packet RAM from word 0. The host waits for the signal to end, reads how
many words the DMA wrote, reads them, and cuts them into messages at the
trailers (the trailer says how many of the words before it are the frame;
the last of those is the CRC byte, which is not part of the message).
"""
import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_DMA0_ADDR

HERE = os.path.dirname(os.path.abspath(__file__))
RAM_BASE = 0


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "rx.pasm"))
    cfg = EngineConfig(clkdiv=0, in_base=8, jmp_pin=8, autopush=True, push_thresh=8,
                       crc_in=True, crc_poly=0x0700, crc_init=0, timeout=16)
    await bench.setup(0, prog, 0, cfg)
    await bench.dma_wide(0, RAM_BASE, 0x7FF, rx=True)     # RX FIFO -> RAM, forever
    await bench.start(1)


async def receive(bench, info):
    # the signal plays for info["clocks"]; the last frame ends >= 400 clocks
    # before that, and the firmware needs < 100 clocks after it
    await bench.run(info["clocks"] + 2000)
    n = ((await bench.read(A_DMA0_ADDR, pop=False)) - RAM_BASE) & 1023
    words = await bench.ram_read(RAM_BASE, n) if n else []
    msgs, frame = [], []
    for w in words:
        if w == 0xFFFF:                  # the firmware found an error: stop
            break
        if w & 0x8000:                   # trailer: nbytes
            nbytes = w & 0xFF
            msgs.append(frame[len(frame) - nbytes:][:nbytes - 1])
            frame = []
        else:
            frame.append(w & 0xFF)
    return msgs[:info["messages"]]
