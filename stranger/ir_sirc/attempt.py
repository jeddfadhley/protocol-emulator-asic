"""Sony SIRC (sigrok "ir_sirc") transmitter on PEMU.

The firmware (sirc_tx.pasm) makes every edge: AGC, spaces, marks and the gap
between frames. The host only queues, per frame, the bit count and the bits
(command bits 0-6, then address, then extended), LSB first.

The judged class is "command"; scenario() also records what the "address"
and "extended" annotations must show (see EXPECTED_FIELDS and check_fields.py).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_SET            # noqa: E402

PIN = 8                        # uo_out[0], always driven
DIV = 999                      # 1000 clocks = 20 us per tick
DECODER = "ir_sirc"
CHANNELS = {"ir": PIN}
OPTIONS = {"polarity": "active-low"}
SAMPLERATE = 50e6
ANNOTATION = "command"

N_MESSAGES = 7
EXPECTED_FIELDS = []           # filled by scenario(): (class, text) in order


def frame(rng):
    """One random SIRC frame: (words for the FIFO, decoder texts)."""
    kind = rng.choice((12, 15, 20))
    cmd = rng.randrange(128)
    if kind == 12:
        addr, ext = rng.randrange(32), None
        bits = cmd | addr << 7
    elif kind == 15:
        addr, ext = rng.randrange(256), None
        bits = cmd | addr << 7
    else:
        addr, ext = rng.randrange(32), rng.randrange(256)
        bits = cmd | addr << 7 | ext << 12
    words = [kind - 1, bits & 0xFFFF]
    if kind > 16:
        words.append(bits >> 16)
    fields = [("command", f"Command: 0x{cmd:02X}"), ("address", f"Address: 0x{addr:02X}")]
    if ext is not None:
        fields.append(("extended", f"Extended: 0x{ext:02X}"))
    return words, fields


async def scenario(b, rng):
    await b.write(A_PIN_SET, 1 << PIN)      # the line idles high (no mark)
    prog = assemble_file(os.path.join(HERE, "sirc_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, set_base=PIN, set_count=1,
                       out_right=True, autopull=True, pull_thresh=16)
    await b.setup(0, prog, 0, cfg)
    await b.start(1)
    EXPECTED_FIELDS.clear()
    want = []
    for _ in range(N_MESSAGES):
        words, fields = frame(rng)
        for w in words:                     # wait for FIFO space, polling rarely
            while (await b.status(0)) >> 5 & 7 >= 4:
                await b.run(20_000)
            await b.push(0, w)
        EXPECTED_FIELDS.extend(fields)
        want.append(fields[0][1])
    while (await b.status(0)) >> 5 & 7:     # every word taken by the engine
        await b.run(20_000)
    # the last frame (at most 3000 + 20 * 1800 us) is now under way, plus the gap
    await b.run(50 * (3000 + 20 * 1800 + 11000))
    return want
