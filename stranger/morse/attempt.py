"""Morse code transmitter on PEMU, judged by sigrok's "morse" decoder.

The firmware (morse_tx.pasm) holds the character -> dit/dah table and makes
all the timing. The host sends, per character, the position of that
character's table entry (from the assembled program's ch_* labels) and one
flag bit "a word ends here"; it never sends dits, dahs or durations.
"""
import os
import sys

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402

PIN = 8                        # uo_out[0], always driven; idles low
DIV = 4                        # 5 clocks per tick
UNIT_TICKS = 32                # fixed by the firmware
UNIT_CLOCKS = UNIT_TICKS * (DIV + 1)      # 160 clocks = 3.2 us at 50 MHz
SAMPLERATE = 50e6
DECODER = "morse"
CHANNELS = {"data": PIN}
OPTIONS = {"timeunit": UNIT_CLOCKS / SAMPLERATE}
ANNOTATION = "word"

LABEL = {"/": "slash", "(": "lparen", "=": "equals", "+": "plus"}
# Every character the firmware's table holds (all codes of 1-5 elements whose
# decoder text is one character, except the accented e).
CHARS = "abcdefghijklmnopqrstuvwxyz0123456789/(=+"

PROG = assemble_file(os.path.join(HERE, "morse_tx.pasm"))


def code_of(ch):
    """The FIFO word for a character: bit 1 = page (0: page 1, 1: page 2),
    bits 2-7 = the entry's offset in its page."""
    addr = PROG.labels["ch_" + LABEL.get(ch, ch)]
    page = addr >> 6
    assert page in (1, 2)
    return (page - 1) << 1 | (addr & 63) << 2


async def scenario(b, rng):
    cfg = EngineConfig(clkdiv=DIV, set_base=PIN, set_count=1, out_right=True)
    await b.setup(0, PROG, 0, cfg)
    await b.start(1)                     # PIN_OUT resets to 0: the line idles low
    want = []
    for _ in range(rng.randint(3, 5)):   # messages, each sent as one burst
        words = ["".join(rng.choice(CHARS) for _ in range(rng.randint(1, 7)))
                 for _ in range(rng.randint(1, 4))]
        fifo = []
        for w in words:
            for i, ch in enumerate(w):
                fifo.append(code_of(ch) | int(i == len(w) - 1))
        await b.send(0, fifo)
        # Let the burst finish (each character is at most 5 * 4 + 7 units)
        # and the line rest well past the decoder's 5-unit flush.
        await b.run(4 * 32 * UNIT_CLOCKS + 20 * UNIT_CLOCKS)
        want += words
    return want
