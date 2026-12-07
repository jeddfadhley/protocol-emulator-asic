"""seven_segment: PEMU drives a common-anode 7-segment display (A-G + DP).

Firmware seven_segment.pasm (engine 0) shows one character per TX FIFO
word, then blanks the display. The host only picks characters from rng,
encodes them as segment patterns (the display's font, which is the data
being sent) and pushes them into the FIFO.

What the decoder shows: one annotation per steady pin state, emitted when
the state changes. So the texts are: ' ' for the blank display before the
first character, then each character followed by ' ' for the blank after
it, except that the final blank never ends and so is never annotated.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_SET            # noqa: E402

BASE = 0                       # uio[0..7]: A B C D E F G DP
DIV = 9                        # 10 clocks per tick: 640 clocks shown, >=320 blank
DECODER = "seven_segment"
CHANNELS = {"a": BASE + 0, "b": BASE + 1, "c": BASE + 2, "d": BASE + 3,
            "e": BASE + 4, "f": BASE + 5, "g": BASE + 6, "dp": BASE + 7}
OPTIONS = {"polarity": "common-anode"}
SAMPLERATE = 50e6
ANNOTATION = "decoded-digit"

# The decoder's own font (sigrok seven_segment pd.py), segments A..G.
# Several patterns may show the same character; any of them may be sent.
FONT = {
    ' ': [(0, 0, 0, 0, 0, 0, 0)],
    '"': [(0, 1, 0, 0, 0, 1, 0)],
    '&': [(1, 1, 0, 1, 1, 1, 1)],
    "'": [(0, 0, 0, 0, 0, 1, 0), (0, 1, 0, 0, 0, 0, 0)],
    ',': [(0, 0, 1, 1, 0, 0, 0)],
    '-': [(0, 0, 0, 0, 0, 0, 1)],
    '.': [(0, 0, 0, 0, 1, 0, 0)],
    '0': [(1, 1, 1, 1, 1, 1, 0)],
    '1': [(0, 1, 1, 0, 0, 0, 0)],
    '2': [(1, 1, 0, 1, 1, 0, 1)],
    '3': [(1, 1, 1, 1, 0, 0, 1)],
    '4': [(0, 1, 1, 0, 0, 1, 1)],
    '5': [(1, 0, 1, 1, 0, 1, 1)],
    '6': [(1, 0, 1, 1, 1, 1, 1)],
    '7': [(1, 1, 1, 0, 0, 1, 0), (1, 1, 1, 0, 0, 0, 0)],
    '8': [(1, 1, 1, 1, 1, 1, 1)],
    '9': [(1, 1, 1, 1, 0, 1, 1)],
    '=': [(1, 0, 0, 0, 0, 0, 1), (0, 0, 0, 1, 0, 0, 1)],
    '?': [(1, 1, 0, 0, 1, 0, 1)],
    'A': [(1, 1, 1, 0, 1, 1, 1)],
    'a': [(1, 1, 1, 1, 1, 0, 1)],
    'b': [(0, 0, 1, 1, 1, 1, 1)],
    'C': [(1, 0, 0, 1, 1, 1, 0)],
    'c': [(0, 0, 0, 1, 1, 0, 1)],
    'd': [(0, 1, 1, 1, 1, 0, 1)],
    'E': [(1, 0, 0, 1, 1, 1, 1)],
    'F': [(1, 0, 0, 0, 1, 1, 1)],
    'G': [(1, 0, 1, 1, 1, 1, 0)],
    'H': [(0, 1, 1, 0, 1, 1, 1)],
    'h': [(0, 0, 1, 0, 1, 1, 1)],
    'I': [(0, 0, 0, 0, 1, 1, 0)],
    'i': [(1, 0, 0, 0, 1, 0, 0), (0, 0, 1, 0, 0, 0, 0)],
    'J': [(0, 1, 1, 1, 1, 0, 0), (0, 1, 1, 1, 0, 0, 0)],
    'j': [(1, 0, 1, 1, 0, 0, 0)],
    'K': [(1, 0, 1, 0, 1, 1, 1)],
    'L': [(0, 0, 0, 1, 1, 1, 0)],
    'M': [(1, 0, 1, 0, 1, 0, 0), (1, 0, 1, 0, 1, 0, 1)],
    'N': [(1, 1, 1, 0, 1, 1, 0)],
    'n': [(0, 0, 1, 0, 1, 0, 1)],
    'o': [(0, 0, 1, 1, 1, 0, 1)],
    'p': [(1, 1, 0, 0, 1, 1, 1)],
    'q': [(1, 1, 1, 0, 0, 1, 1)],
    'R': [(1, 1, 0, 0, 1, 1, 0)],
    'r': [(0, 0, 0, 0, 1, 0, 1)],
    't': [(0, 0, 0, 1, 1, 1, 1)],
    'u': [(0, 0, 1, 1, 1, 0, 0)],
    'V': [(0, 1, 0, 1, 0, 1, 0), (0, 1, 0, 0, 1, 1, 1), (0, 1, 1, 1, 1, 1, 0)],
    'v': [(0, 1, 0, 0, 0, 1, 1)],
    'W': [(0, 1, 0, 1, 0, 1, 1)],
    'x': [(0, 0, 1, 0, 1, 0, 0)],
    'y': [(0, 1, 1, 1, 0, 1, 1)],
    'Z': [(1, 1, 0, 1, 1, 0, 0)],
    '^': [(1, 1, 0, 0, 0, 1, 0)],
    '_': [(0, 0, 0, 1, 0, 0, 0)],
}
BLANK = ' '


def encode(segs, dp):
    """Segment tuple (A..G) and decimal point -> FIFO word (bit k lit)."""
    return sum(s << k for k, s in enumerate(segs)) | dp << 7


async def scenario(b, rng):
    prog = assemble_file(os.path.join(os.path.dirname(__file__), "seven_segment.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=BASE, out_count=8)
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_SET, 0xFF << BASE)  # common anode: high = segment off
    await b.start(1)

    words, want = [], [BLANK]               # the blank display before the first
    for _ in range(rng.randrange(20, 41)):
        ch = rng.choice(list(FONT))
        # a blank with no DP would merge with the blanks around it
        dp = 1 if ch == BLANK else rng.randrange(2)
        words.append(encode(rng.choice(FONT[ch]), dp))
        want += [ch + ('.' if dp else ''), BLANK]
    want.pop()                              # the last blank never ends
    await b.send(0, words)
    await b.run(6 * 100 * (DIV + 1))        # let the last characters show
    return want
