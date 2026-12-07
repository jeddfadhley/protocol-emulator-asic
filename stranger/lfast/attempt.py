"""LFAST transmitter on PEMU, judged by sigrok's lfast decoder.

Firmware: lfast_tx.pasm (engine 0). It sends the sync pattern, the header and
the payload, the sleep bit and an idle gap; it reads the payload size from
the header itself. The host only builds the frame bytes (header + payload),
puts them in the packet RAM and starts DMA channel 0, which feeds the TX FIFO
at wire speed. One bit = 10 clocks (5 Mbit/s at 50 MHz).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402

PIN = 8                        # uo_out[0], always driven, resets low (idle)
BIT = 10                       # clocks per bit (CLKDIV 0, 10 ticks a bit)
DECODER = "lfast"
CHANNELS = {"data": PIN}
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "payload"

SIZES = {0: 1, 1: 4, 2: 8, 3: 12, 4: 16, 5: 32, 6: 64, 7: 36}   # header size id -> bytes


def make_frames(rng):
    """One frame of every payload size plus several single-byte frames, in a
    random order; data channels A-H (types 4-11), random payload bytes."""
    sizes = list(range(8)) + [0] * 8
    rng.shuffle(sizes)
    frames = []
    for s in sizes:
        ch = rng.randrange(4, 12)
        # CTS: the opposite of the type's last bit, so the header ends with a
        # one-bit run (see NOTES.md: the decoder's 9.4-bit header timeout).
        cts = 1 - (ch & 1)
        payload = [rng.randrange(256) for _ in range(SIZES[s])]
        frames.append((s << 5 | ch << 1 | cts, payload))
    return frames


def pack(frames):
    words = []
    for header, payload in frames:
        b = [header] + payload
        if len(b) % 2:
            b.append(0)                      # pad: the firmware drops it
        words += [b[i] << 8 | b[i + 1] for i in range(0, len(b), 2)]
    return words


async def scenario(b, rng):
    frames = make_frames(rng)
    words = pack(frames)
    prog = assemble_file(os.path.join(HERE, "lfast_tx.pasm"))
    cfg = EngineConfig(clkdiv=0, out_base=PIN, out_count=1, set_base=PIN, set_count=1,
                       autopull=True, pull_thresh=16)
    await b.setup(0, prog, 0, cfg)
    await b.ram_write(0, words)
    await b.run(200)                         # some idle line first
    await b.dma_wide(0, 0, len(words))       # DMA channel 0: RAM -> TX FIFO
    await b.start(1)
    bits = sum(16 + 8 + 8 * len(p) + 1 + 33 for _, p in frames)
    await b.run(bits * BIT + 100 * len(frames) + 2000)
    return [f"{v:02X}" for _, p in frames for v in p]
