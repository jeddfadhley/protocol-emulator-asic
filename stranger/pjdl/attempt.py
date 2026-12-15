"""PJDL (PJON's Padded Jittering Data Link), mode 1, sent by PEMU firmware.

pjdl_tx.pasm makes every edge: the frame initializer (three sync pads), each
byte's sync pad and its eight data bits, LSB first. The host only pushes one
word per byte: (byte << 1) | first_byte_of_frame. Frames are random length
and random content from rng; the decoder's "frame_bytes" annotation shows
each frame as "INIT xx yy ...", flushed after the line idles low."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_CLR            # noqa: E402

PIN = 12                       # uo_out[4], always driven
DIV = 199                      # 200 clocks = 4 us per tick
DECODER = "pjdl"
CHANNELS = {"data": PIN}
OPTIONS = {"mode": 1}
SAMPLERATE = 50e6
ANNOTATION = "frame_bytes"

US = 50                        # clocks per microsecond
BYTE_US = 4 * (29 + 11 + 8 * 11 + 2)   # pad + sync low + bits + gap
IDLE_US = 800                  # > 516 us of low: the decoder's idle/flush


async def scenario(b, rng):
    prog = assemble_file(os.path.join(HERE, "pjdl_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=PIN, out_count=1, set_base=PIN, set_count=1,
                       out_right=True)
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_CLR, 1 << PIN)       # the line idles low
    await b.start(1)
    await b.run(IDLE_US * US)

    want = []
    for _ in range(rng.randint(3, 5)):
        frame = [rng.randrange(256) for _ in range(rng.randint(1, 12))]
        words = [(v << 1) | (i == 0) for i, v in enumerate(frame)]
        t0 = b.cycles
        await b.send(0, words)
        total = (len(frame) * BYTE_US + 3 * 4 * 40 + IDLE_US) * US
        await b.run(max(0, total - (b.cycles - t0)))
        want.append("INIT " + " ".join(f"{v:02x}" for v in frame))
    return want
