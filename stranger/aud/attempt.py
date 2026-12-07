"""AUD (Renesas Advanced User Debugger, branch-trace mode) sending side.

Firmware aud_bt.pasm drives AUDCK, nAUDSYNC and AUDATA[3:0]. Each message is
a branch destination sent with a random command (8/9/A/B: 1, 2, 4 or 8
address nibbles); the decoder fills the nibbles not sent from the previous
address, so the expected text is computed the same way."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402

D0, SYNC, CK = 8, 12, 13       # AUDATA0..3 = pins 8..11
DIV = 1                        # 2 clocks per tick
DECODER = "aud"
CHANNELS = {"audck": CK, "naudsync": SYNC, "audata3": D0 + 3, "audata2": D0 + 2,
            "audata1": D0 + 1, "audata0": D0}
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "dest"
NMSG = 40


async def scenario(b, rng):
    prog = assemble_file(os.path.join(os.path.dirname(__file__), "aud_bt.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=D0, out_count=4, set_base=SYNC, set_count=1,
                       side_base=CK, out_right=True, autopull=True, pull_thresh=16, y=3)
    await b.setup(0, prog, 0, cfg)
    await b.start(1)
    words, want, last = [], [], 0
    for _ in range(NMSG):
        k = rng.randrange(4)                 # command 8+k: 2**k nibbles
        n = 1 << k
        addr = rng.getrandbits(32)
        val = addr & ((1 << (4 * n)) - 1)
        words.append((8 + k) | (n - 1) << 4)
        for i in range(0, n, 4):
            words.append((val >> (4 * i)) & 0xFFFF)
        mask = (1 << (4 * n)) - 1
        last = (last & ~mask & 0xFFFFFFFF) | val
        want.append("0x%08X" % last)
    await b.send(0, words)
    await b.run(400)                         # let the last message finish
    return want
