"""Signature analysis (sigrok "signature"): PEMU drives START, STOP, CLOCK
and DATA of a gated data stream; the decoder shows the HP 5004A signature
of the bits clocked while the gate was open.

The firmware (signature_tx.pasm) makes every edge. The host only feeds the
bit count and the bits. The expected texts are computed here by an
independent model of the 16-bit signature register (feedback taps 7, 9,
12, 16), since that is what the content we send should decode to."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402

START, STOP, CLK, DATA = 8, 9, 10, 11       # uo_out[0..3]
DIV = 1
DECODER = "signature"
CHANNELS = {"start": START, "stop": STOP, "clk": CLK, "data": DATA}
OPTIONS = {"clk_edge": "f"}           # = "falling"; see NOTES.md
SAMPLERATE = 50e6
ANNOTATION = "signature"

HP_CHARS = "0123456789ACFHPU"


def signature(bits):
    """HP 5004A signature of a bit sequence (first bit first)."""
    reg = 0
    for b in bits:
        fb = ((reg >> 6) ^ (reg >> 8) ^ (reg >> 11) ^ (reg >> 15) ^ b) & 1
        reg = ((reg << 1) | fb) & 0xFFFF
    # displayed most significant nibble first (stage 16..13 first)
    return "".join(HP_CHARS[(reg >> s) & 15] for s in (12, 8, 4, 0))


def pack(bits):
    words = []
    for i in range(0, len(bits), 16):
        chunk = bits[i:i + 16]
        words.append(sum(b << k for k, b in enumerate(chunk)))
    return words


async def scenario(b, rng):
    prog = assemble_file(os.path.join(os.path.dirname(__file__), "signature_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=DATA, out_count=1, set_base=START,
                       set_count=2, side_base=CLK, out_right=True, autopull=True,
                       pull_thresh=16)
    await b.setup(0, prog, 0, cfg)
    await b.start(1)
    want = []
    lengths = [1, 2, 16, 17] + [rng.randrange(1, 200) for _ in range(8)]
    rng.shuffle(lengths)
    for n in lengths:
        bits = [rng.randrange(2) for _ in range(n)]
        await b.send(0, [n - 1] + pack(bits))
        want.append(signature(bits))
    await b.run(2000)                       # let the last message finish
    return want
