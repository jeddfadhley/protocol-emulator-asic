"""T55xx downlink (reader -> tag write commands) for sigrok's t55xx decoder.

The firmware t55xx_write.pasm drives the 125 kHz field on one pin as a square
wave and switches it off for ~25 field clocks between bits (write gaps); a bit
is the field-on stretch between two gaps (0: 23.5 FC, 1: 54.5 FC). The host
only feeds each frame as (bit count - 1) followed by the bits, MSB first.

Frames are standard writes (opcode, lock, 32 data bits, 3 address bits: 38
bits) or protected writes (opcode, 32-bit password, lock, data, address: 70
bits), all fields from rng. The decoder's "data" annotation shows each frame's
data word as "Data: %X"."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_CLR            # noqa: E402

PIN = 8                        # uo_out[0]
DIV = 199                      # 200 clocks per tick = half a 125 kHz period
DECODER = "t55xx"
CHANNELS = {"data": PIN}
OPTIONS = {}                   # defaults: 125 kHz coil, gap > 20 FC, 0: 16-31 FC, 1: 48-63 FC
SAMPLERATE = 50e6
ANNOTATION = "data"
FC = 400                       # clocks per field clock


def bits_of(v, n):
    return [(v >> (n - 1 - i)) & 1 for i in range(n)]


def frame(rng):
    opcode = [1, rng.randrange(2)]          # 10 = page 0, 11 = page 1
    lock = rng.randrange(2)
    data = rng.getrandbits(32)
    addr = rng.randrange(8)
    if rng.randrange(2):
        pwd = rng.getrandbits(32)
        bits = opcode + bits_of(pwd, 32) + [lock] + bits_of(data, 32) + bits_of(addr, 3)
    else:
        bits = opcode + [lock] + bits_of(data, 32) + bits_of(addr, 3)
    return bits, f"Data: {data:X}"


def words_of(bits):
    padded = bits + [0] * (-len(bits) % 16)
    return [len(bits) - 1] + [int("".join(map(str, padded[i:i + 16])), 2)
                              for i in range(0, len(padded), 16)]


async def scenario(b, rng):
    prog = assemble_file(os.path.join(HERE, "t55xx_write.pasm"))
    cfg = EngineConfig(clkdiv=DIV, side_base=PIN, autopull=True, pull_thresh=16)
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_CLR, 1 << PIN)      # field pin starts low
    await b.start(1)
    await b.run(100 * FC)                   # field on before the first command
    want = []
    for _ in range(8):
        bits, text = frame(rng)
        for w in words_of(bits):
            while (await b.status(0)) >> 5 & 7 >= 4:   # TX FIFO full: wait
                await b.run(10 * FC)
            await b.push(0, w)
        want.append(text)
    while (await b.status(0)) >> 5 & 7:     # until the last word is taken
        await b.run(10 * FC)
    # what is left of the last frame (at most 70 bits of at most 51 + 110
    # ticks each), then the >64 FC trailer that ends it for the decoder
    await b.run(70 * 161 * 200 + 200 * FC)
    return want
