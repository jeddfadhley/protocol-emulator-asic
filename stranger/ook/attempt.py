"""ook: sigrok's on-off-keying decoder, Manchester with a 1010 preamble.

Engine 0 runs ook_tx.pasm. Each frame is a 0101 0101 preamble, random data
bits from rng (MSB first) and a stop bit 1, all generated and timed by the
firmware; the host only feeds the bit count and the data words. The decoder
shows one "1010" annotation per decoded bit: the preamble's bits 1-7 (bit 0
is the first edge and is never shown), the data bits and the stop bit."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402

PIN = 8                        # uo_out[0], always driven, idles low
DIV = 1                        # 2 clocks per tick; H = 8 ticks = 16 clocks
DECODER = "ook"
CHANNELS = {"data": PIN}
OPTIONS = {"decodeas": "Manchester", "preamble": "1010", "preamlen": "7",
           "invert": "no"}
SAMPLERATE = 50e6
ANNOTATION = "1010"

PREAMBLE_SHOWN = "1010101"     # preamble bits 1..7 (bit 0 is swallowed)


def frame_words(bits):
    words = [len(bits) - 1]
    for i in range(0, len(bits), 16):
        chunk = bits[i:i + 16]
        w = 0
        for k, b in enumerate(chunk):
            w |= b << (15 - k)
        words.append(w)
    return words


async def scenario(b, rng):
    prog = assemble_file(os.path.join(HERE, "ook_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=PIN, out_count=1, set_base=PIN,
                       set_count=1, autopull=True, pull_thresh=16)
    await b.setup(0, prog, 0, cfg)
    await b.start(1)
    want = []
    total_bits = 0
    for _ in range(8):
        n = rng.randint(1, 64)
        bits = [rng.randrange(2) for _ in range(n)]
        await b.send(0, frame_words(bits))
        want += list(PREAMBLE_SHOWN) + [str(v) for v in bits] + ["1"]
        total_bits += 8 + n + 1 + 9
    # Let the last frames finish: 32 clocks per bit, plus the idle gap.
    await b.run(32 * total_bits + 2000)
    return want
