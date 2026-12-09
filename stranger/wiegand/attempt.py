"""Wiegand (26-bit H10301 and 34-bit) card reads, sent by wiegand_tx.pasm.

D0 is GPIO pin 0 and D1 GPIO pin 1, open collector: PIN_OUT stays 0 and the
firmware drives PINDIRS, so a released line reads high (pulled up). The
firmware computes both parity bits with the engine's CRC unit; the host only
feeds the half-lengths and the two data halves. sigrok's decoder shows each
frame as "<n> bits <bits>" in its "state" annotation."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402

D0, D1 = 0, 1
DIV = 249                      # 250 clocks per tick: 5 us at 50 MHz
DECODER = "wiegand"
CHANNELS = {"d0": D0, "d1": D1}
OPTIONS = {"active": "low", "bitwidth_ms": 1}
SAMPLERATE = 50e6
ANNOTATION = "state"


def frame_bits(k, data):
    """The 2k + 2 bits on the wire: even parity, 2k data bits, odd parity."""
    bits = [(data >> (2 * k - 1 - i)) & 1 for i in range(2 * k)]
    pe = sum(bits[:k]) & 1
    po = 1 - (sum(bits[k:]) & 1)
    return [pe] + bits + [po]


async def scenario(b, rng):
    prog = assemble_file(os.path.join(HERE, "wiegand_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, set_base=D0, set_count=2,
                       crc_out=True, crc_poly=0x8000)
    await b.setup(0, prog, 0, cfg)
    await b.start(1)
    want = []
    for _ in range(8):
        k = rng.choice((12, 16))             # 26-bit or 34-bit format
        data = rng.getrandbits(2 * k)
        h1 = (data >> k) << (16 - k)         # MSB-aligned halves
        h2 = (data & ((1 << k) - 1)) << (16 - k)
        await b.send(0, [k - 1, h1, k - 1, k - 1, h2], polls=2_000_000)
        bits = frame_bits(k, data)
        want.append(f"{len(bits)} bits {''.join(map(str, bits))}")
    await b.run(700_000)                     # the last frame and its end gap
    return want
