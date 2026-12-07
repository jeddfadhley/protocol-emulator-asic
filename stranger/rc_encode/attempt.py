"""rc_encode (xx1527 line coding) sent by PEMU firmware rc_tx.pasm.

Each frame carries a random 20-bit address and 4 random key bits. The
decoder's "code-word-addr" annotation shows the address, which is what we
check. The key bits are sent too (shown in "code-word-data")."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402

PIN = 8                        # uo_out[0]
DIV = 4                        # 5 clocks per tick; a = 8 ticks = 40 clocks
DECODER = "rc_encode"
CHANNELS = {"data": PIN}
OPTIONS = {"linecoding": "xx1527"}
SAMPLERATE = 50e6
ANNOTATION = "code-word-addr"

FRAMES = 10
FRAME_CLOCKS = (24 * 32 + 8 + 258) * (DIV + 1)


async def scenario(b, rng):
    frames = [(rng.randrange(1 << 20), rng.randrange(16)) for _ in range(FRAMES)]
    prog = assemble_file(os.path.join(HERE, "rc_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, set_base=PIN, set_count=1, out_right=True,
                       autopull=True, pull_thresh=12, y=23)
    await b.setup(0, prog, 0, cfg)
    await b.start(1)                        # the line idles low (reset value)
    await b.run(100)
    words = []
    for addr, key in frames:
        v = addr | key << 20                # bit i is sent i-th: A0..A19, K0..K3
        words += [v & 0xFFF, v >> 12]
    await b.send(0, words)
    await b.run(3 * FRAME_CLOCKS)           # the last frames still in the FIFO
    return [f"Address 0x{a & 0xFF:X} {(a >> 8) & 0xFF:X} {a >> 16:X}" for a, _ in frames]
