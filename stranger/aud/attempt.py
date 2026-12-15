"""AUD (Renesas Advanced User Debugger, branch-trace mode) transmitter.

aud_tx.pasm drives AUDCK, nAUDSYNC and AUDATA[3:0]. Each message is a
command nibble (8/9/A/B = 1/2/4/8 address nibbles) sent with SYNC high,
then the address nibbles LSB first with SYNC low. The decoder keeps the
upper nibbles of the previous address, so the expected text is the merged
32-bit address."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402

CLK, SYNC = 8, 9               # uo_out[0], uo_out[1]
DATA = 10                      # AUDATA0..3 on pins 10..13 (uo_out[2..5])
DIV = 1
DECODER = "aud"
CHANNELS = {"audck": CLK, "naudsync": SYNC, "audata0": DATA, "audata1": DATA + 1,
            "audata2": DATA + 2, "audata3": DATA + 3}
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "dest"


async def scenario(b, rng):
    prog = assemble_file(os.path.join(os.path.dirname(__file__), "aud_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=DATA, out_count=4, set_base=SYNC,
                       set_count=5, side_base=CLK, out_right=True,
                       autopull=True, pull_thresh=16)
    await b.setup(0, prog, 0, cfg)
    await b.start(1)
    words, want, last = [], [], 0
    codes = [0, 1, 2, 3] * 4 + [rng.randrange(4) for _ in range(8)]
    rng.shuffle(codes)
    for code in codes:
        n = 1 << code
        mask = (1 << (4 * n)) - 1
        v = rng.getrandbits(4 * n)
        last = (last & ~mask & 0xFFFFFFFF) | v
        want.append(f"0x{last:08X}")
        words.append(0x8 | code)
        words.append(v & 0xFFFF)
        if n == 8:
            words.append(v >> 16)
    await b.send(0, words)
    await b.run(2000)
    return want
