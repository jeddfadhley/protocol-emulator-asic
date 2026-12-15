"""PJDL (mode 1) transmitter on PEMU, judged by sigrok's "pjdl" decoder.

Engine 0 runs pjdl_tx.pasm, which makes every bit of the wire signal:
frame init (3 sync pads), and per byte a sync pad and 8 data bits, LSB
first. The host only feeds words (bit 0 = "frame init first", bits 8..1 =
the byte) and waits for the line to go idle between frames.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402

PIN = 12                       # uo_out[4], always driven, resets low (PJDL idle)
DIV = 99                       # 100 clocks per tick = 2 us at 50 MHz
DECODER = "pjdl"
CHANNELS = {"data": PIN}
OPTIONS = {"mode": 1}
SAMPLERATE = 50e6
ANNOTATION = "frame_bytes"

IDLE_CLOCKS = 30_000                        # > 516 us of low: decoder's IDLE


async def scenario(b, rng):
    prog = assemble_file(os.path.join(os.path.dirname(__file__), "pjdl_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=PIN, out_count=1, set_base=PIN, set_count=1,
                       out_right=True)
    await b.setup(0, prog, 0, cfg)
    await b.start(1)
    await b.run(IDLE_CLOCKS)                # idle low before the first frame
    want = []
    for _ in range(rng.randint(3, 5)):
        frame = [rng.randrange(256) for _ in range(rng.randint(1, 10))]
        words = [(v << 1) | (1 if i == 0 else 0) for i, v in enumerate(frame)]
        await b.send(0, words)
        # wait until the engine has sent everything and is stalled on its
        # `pull` (PC 0, STALLED, TX FIFO empty), then hold the line idle long
        # enough for the decoder to end the frame
        while True:
            st = await b.status(0)
            if st & (1 << 11) and (st & 0x801F) == 0 and not (st >> 5) & 7:
                break
            await b.run(1000)
        await b.run(IDLE_CLOCKS)
        want.append("INIT " + " ".join(f"{v:02x}" for v in frame))
    return want
