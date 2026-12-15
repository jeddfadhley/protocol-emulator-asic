"""graycode: a 4-bit absolute Gray-code encoder driven by PEMU firmware.

gray_tx.pasm (engine 0) takes binary positions 0-15 from the TX FIFO, converts
each to Gray code with a jump table and drives the four code bits on pins 8-11
(uo_out[3:0]) together, holding each position for 20 ticks of 10 clocks.

The message is a random walk of the encoder shaft: every step moves by a
random signed amount d in -7..-1, +1..+7 (|d| = 8 is half a turn, which the
decoder shows as "±π" and does not count). The host only adds d to the
position modulo 16 (what the shaft does); the firmware does the Gray coding
and all the signalling.

The decoder's "count" annotation carries the accumulated position: it starts
at 0 and each annotation shows a count when the next step replaces it, so
the texts are the counts before every step (the count after the last step
stays open, as sigrok never closes it).
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402

BASE = 8                       # uo_out[0]..uo_out[3] = D0..D3
NBITS = 4
DIV = 9                        # 10 clocks per tick; 20 ticks per position
DECODER = "graycode"
CHANNELS = {f"d{i}": BASE + i for i in range(NBITS)}
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "count"
STEPS = 64


async def scenario(b, rng):
    prog = assemble_file(os.path.join(os.path.dirname(__file__), "gray_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, set_base=BASE, set_count=NBITS, out_right=True)
    await b.setup(0, prog, 0, cfg)
    await b.start(1)                        # pins start at 0: position 0
    pos, count = 0, 0
    want, words = [], []
    for _ in range(STEPS):
        d = rng.choice([-1, 1]) * rng.randint(1, 7)
        want.append(str(count))             # the count this step closes
        pos = (pos + d) % 16
        count += d
        words.append(pos)
    await b.send(0, words)
    await b.run(8 * 20 * (DIV + 1))         # let the queued positions go out
    return want
