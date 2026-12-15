"""Morse code transmitter on PEMU, judged by sigrok's "morse" decoder.

Firmware: morse_tx.pasm (engine 0) keys pin 8 (uo_out[0]): high = key down.
It makes all the timing: dit 1 unit, dah 3, element gap 1, letter gap 3,
word gap 7 (1 unit = 32 ticks = 128 clocks at CLKDIV 3).
Host: looks up each character's dot/dash pattern (the ITU table, which the
decoder also holds) and pushes one FIFO word per character; see NOTES.md.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import R_STATUS, engine_base  # noqa: E402

PIN = 8                        # uo_out[0], always driven, resets low
DIV = 3                        # 4 clocks per tick
UNIT = 32 * (DIV + 1)          # clocks per Morse unit (32 ticks)
DECODER = "morse"
CHANNELS = {"data": PIN}
SAMPLERATE = 50e6
OPTIONS = {"timeunit": UNIT / SAMPLERATE}
ANNOTATION = "word"

# ITU-R M.1677-1 codes, as in the decoder's table (single-character ASCII
# entries only).
CODES = {
    'a': '.-', 'b': '-...', 'c': '-.-.', 'd': '-..', 'e': '.', 'f': '..-.',
    'g': '--.', 'h': '....', 'i': '..', 'j': '.---', 'k': '-.-', 'l': '.-..',
    'm': '--', 'n': '-.', 'o': '---', 'p': '.--.', 'q': '--.-', 'r': '.-.',
    's': '...', 't': '-', 'u': '..-', 'v': '...-', 'w': '.--', 'x': '-..-',
    'y': '-.--', 'z': '--..',
    '1': '.----', '2': '..---', '3': '...--', '4': '....-', '5': '.....',
    '6': '-....', '7': '--...', '8': '---..', '9': '----.', '0': '-----',
    '.': '.-.-.-', ',': '--..--', ':': '---...', '?': '..--..',
    '-': '-....-', '/': '-..-.', '(': '-.--.', ')': '-.--.-', '=': '-...-',
    '+': '.-.-.', '@': '.--.-.',
}
CHARS = sorted(CODES)


def encode(ch, word_end, msg_end):
    """One FIFO word: [15:13] n-1, then n elements (1 = dah), then the gap
    bits: end of word, and (after an end of word) end of message."""
    code = CODES[ch]
    bits = [(len(code) - 1) >> 2 & 1, (len(code) - 1) >> 1 & 1, (len(code) - 1) & 1]
    bits += [1 if c == '-' else 0 for c in code] + [1 if word_end else 0]
    if word_end:
        bits.append(1 if msg_end else 0)
    v = 0
    for i, b in enumerate(bits):
        v |= b << (15 - i)
    return v


async def idle(b):
    """Wait until engine 0 has sent everything and sits in `pull` again."""
    while True:
        st = await b.read(engine_base(0) + R_STATUS, pop=False)
        if (st >> 5) & 7 == 0 and st & (1 << 11):
            return
        await b.run(UNIT)


async def scenario(b, rng):
    prog = assemble_file(os.path.join(os.path.dirname(__file__), "morse_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, set_base=PIN, set_count=1, out_base=PIN)
    await b.setup(0, prog, 0, cfg)
    await b.start(1)
    want, data = [], []
    for _ in range(6):                                  # messages
        words = ["".join(rng.choice(CHARS) for _ in range(rng.randint(1, 7)))
                 for _ in range(rng.randint(1, 5))]
        for j, w in enumerate(words):
            for i, ch in enumerate(w):
                data.append(encode(ch, i == len(w) - 1, j == len(words) - 1))
        want += words
    # One continuous stream: send() keeps the 4-word FIFO topped up, so the
    # engine never waits in `pull` and every gap is timed by the firmware.
    await b.send(0, data)
    await idle(b)
    await b.run(12 * UNIT)                              # final timeout flushes the last word
    return want
