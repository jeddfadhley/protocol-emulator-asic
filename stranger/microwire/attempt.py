"""Microwire controller: 93C46-style (x16, 6-bit address) commands.

The firmware (microwire_tx.pasm) drives CS, SK and SI. The host only feeds
each frame as words: the clock count minus one, then the bits MSB first.
The decoder's "si-bit" annotations ("SI bit: b") must show every bit after
the start bit, in order, for every frame."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402

CS, SK, SI, SO = 8, 9, 10, 11   # uo_out[0..3]; SO is not driven by anyone (stays 0)
DIV = 6                          # 7 clocks per tick, 28 clocks per bit: 1.79 MHz
DECODER = "microwire"
CHANNELS = {"cs": CS, "sk": SK, "si": SI, "so": SO}
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "si-bit"


def bits(value, n):
    return [(value >> (n - 1 - i)) & 1 for i in range(n)]


def command(rng):
    """One 93C46 (x16) instruction as a bit list, start bit first."""
    kind = rng.choice(["READ", "WRITE", "ERASE", "EWEN", "EWDS", "ERAL", "WRAL"])
    addr = rng.randrange(64)
    dc = rng.randrange(16)                     # don't-care address bits
    if kind == "READ":                         # 16 more clocks read the word (SI low)
        return [1] + bits(0b10, 2) + bits(addr, 6) + [0] * 16
    if kind == "WRITE":
        return [1] + bits(0b01, 2) + bits(addr, 6) + bits(rng.randrange(65536), 16)
    if kind == "ERASE":
        return [1] + bits(0b11, 2) + bits(addr, 6)
    sub = {"EWEN": 0b11, "EWDS": 0b00, "ERAL": 0b10, "WRAL": 0b01}[kind]
    b = [1] + bits(0b00, 2) + bits(sub, 2) + bits(dc, 4)
    if kind == "WRAL":
        b += bits(rng.randrange(65536), 16)
    return b


def frame_words(b):
    words = [len(b) - 1]
    padded = b + [0] * (-len(b) % 16)
    for i in range(0, len(padded), 16):
        words.append(int("".join(map(str, padded[i:i + 16])), 2))
    return words


async def scenario(bench, rng):
    prog = assemble_file(os.path.join(HERE, "microwire_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=SI, out_count=1, side_base=CS,
                       autopull=True, pull_thresh=16)
    await bench.setup(0, prog, 0, cfg)
    await bench.start(1)
    frames = [command(rng) for _ in range(rng.randrange(10, 16))]
    words, want, clocks = [], [], 0
    for b in frames:
        words += frame_words(b)
        want += [f"SI bit: {v}" for v in b[1:]]
        clocks += (4 + 1 + 4 * len(b) + 1) * (DIV + 1)
    await bench.send(0, words)
    await bench.run(clocks + 100)               # let the last frames finish
    return want
