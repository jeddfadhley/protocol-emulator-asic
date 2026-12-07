"""LFAST transmitter on PEMU, read by sigrok's "lfast" decoder.

Engine 0 runs lfast_tx.pasm: it sends each frame NRZ, MSB first, at
5 Mbit/s (10 clocks per bit at 50 MHz): the sync pattern 0xA84B (made by
the firmware), the header byte and payload bytes the host feeds through the
TX FIFO, the sleep bit (0) and an idle gap. The host only packs the bytes
into 16-bit words and gives the frame length in bits.

Each frame: payload size code, data channel (A-H) and CTS bit, and the
payload bytes, all from rng. The decoder shows each payload byte of a data
channel frame as two hex digits in its "payload" annotations.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402

PIN = 8                        # uo_out[0], always driven, low after reset
DIV = 4                        # 5 clocks per tick, 2 ticks per bit
DECODER = "lfast"
CHANNELS = {"data": PIN}
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "payload"

SIZES = {0: 1, 1: 4, 2: 8, 3: 12, 4: 16, 5: 32, 6: 64, 7: 36}   # size code -> bytes
FRAMES = 8


def frame_words(header, payload):
    """Length word, then header + payload packed MSB first into 16-bit words."""
    data = [header] + list(payload)
    nbits = 16 + 8 * len(data)
    if len(data) % 2:
        data.append(0)                      # padding, never sent
    words = [nbits - 1]
    words += [data[i] << 8 | data[i + 1] for i in range(0, len(data), 2)]
    return words


def make_frames(rng):
    frames = []
    for _ in range(FRAMES):
        size = rng.randrange(8)
        ch = rng.randrange(0b0100, 0b1100)          # data channels A-H
        cts = rng.randrange(2)
        header = size << 5 | ch << 1 | cts
        payload = [rng.randrange(256) for _ in range(SIZES[size])]
        frames.append((header, payload))
    return frames


async def scenario(b, rng):
    prog = assemble_file(os.path.join(HERE, "lfast_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=PIN, set_base=PIN, set_count=1,
                       autopull=True, pull_thresh=16)
    await b.setup(0, prog, 0, cfg)
    await b.start(1)
    await b.run(200)                        # idle low before the first frame
    want = []
    frames = make_frames(rng)
    for header, payload in frames:
        await b.send(0, frame_words(header, payload))
        want += [f"{v:02X}" for v in payload]
    # Wait until the engine is back at its pull, stalled, with the FIFO empty:
    # every frame, its sleep bit and the idle gap after it have been sent.
    frame_pc = prog.labels["frame"]
    while True:
        st = await b.status(0)
        pc = (st & 31) | (st >> 15 & 1) << 5
        if (st >> 5) & 7 == 0 and st >> 11 & 1 and pc == frame_pc:
            break
        await b.run(50)
    await b.run(200)
    return want
