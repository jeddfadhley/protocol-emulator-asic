"""Modified Miller (ISO 14443A reader-to-card coding), sigrok decoder "miller".

The firmware miller_tx.pasm does the whole line coding: SOF, the per-bit
Miller rule (which depends on the previous bit), the pauses, EOF and the
idle gap. The host only sends, per message, the number of data bits and
the bits themselves (packed 16 per word, first bit in bit 0).

The decoder's "bitstring" annotation shows, in line order, the SOF 0, the
data bits and the EOF 0, with a space after every 4th bit.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_SET            # noqa: E402

PIN = 12                        # uo_out[4]
DIV = 28                        # 29 clocks per tick, 16 ticks per bit
CLOCKS_PER_BIT = 16 * (DIV + 1)  # 464 clocks: 107.76 kbit/s (ISO: 105.9)
DECODER = "miller"
CHANNELS = {"data": PIN}
OPTIONS = {"baudrate": round(50_000_000 / CLOCKS_PER_BIT), "edge": "falling"}
SAMPLERATE = 50e6
ANNOTATION = "bitstring"


def expected(bits):
    line = [0] + bits + [0]          # SOF, data, EOF
    s = ""
    for i, b in enumerate(line, 1):
        s += str(b)
        if i % 4 == 0:
            s += " "
    return s


async def scenario(b, rng):
    prog = assemble_file(os.path.join(os.path.dirname(__file__), "miller_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, set_base=PIN, set_count=1, out_base=PIN,
                       out_right=True, autopull=True, pull_thresh=16)
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_SET, 1 << PIN)      # the line idles high (no pause)
    await b.start(1)
    want = []
    total = 0
    for _ in range(12):
        n = rng.randint(1, 64)
        bits = [rng.randrange(2) for _ in range(n)]
        words = [n]
        for i in range(0, n, 16):
            words.append(sum(bit << k for k, bit in enumerate(bits[i:i + 16])))
        await b.send(0, words)
        want.append(expected(bits))
        total += n + 2 + 7
    await b.run(total * CLOCKS_PER_BIT + 20 * CLOCKS_PER_BIT)
    return want
