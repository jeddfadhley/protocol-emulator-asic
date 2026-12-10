"""ir_irmp attempt: NEC infrared frames sent by PEMU firmware (nec_tx.pasm).

IRMP (the library behind sigrok's ir_irmp) detects the protocol by itself.
We send NEC frames: a 16-bit address and an 8-bit command followed by its
inverse, LSB first. IRMP reports protocol NEC (2), the 16-bit address and
the 8-bit command. A frame identical to the one before it, within IRMP's
150 ms auto-repetition window (our frames are ~40 ms apart), is flagged
"repeat" by IRMP, so the expected text says so too.

The chip clock is 2 MHz here (SAMPLERATE): IR timing is in hundreds of
microseconds, and a 50 MHz trace of a 70 ms frame takes minutes to simulate.
The firmware's timing is set by CLKDIV only; see NOTES.md.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_SET, A_PIN_OE  # noqa: E402

PIN = 0                        # uio[0]: reads high (pulled up) until driven
CLK = 2_000_000                # chip clock, Hz (a multiple of IRMP's 20 kHz)
TICK_US = 70                   # one engine tick; the NEC unit 560 us = 8 ticks
DIV = CLK * TICK_US // 1_000_000 - 1

DECODER = "ir_irmp"
CHANNELS = {"ir": PIN}
OPTIONS = {"polarity": "active-low"}
SAMPLERATE = float(CLK)
ANNOTATION = "packet"

N_FRAMES = 8


def frame_ticks(addr, cmd):
    """Ticks the firmware spends on one frame, including the gap after it."""
    word = addr | cmd << 16 | (cmd ^ 0xFF) << 24
    ones = bin(word).count("1")
    return 1 + 128 + 64 + 32 * 16 + ones * 16 + 8 + 3 + 576


async def scenario(b, rng):
    frames = [(rng.randrange(1 << 16), rng.randrange(256)) for _ in range(N_FRAMES)]
    prog = assemble_file(os.path.join(HERE, "nec_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, set_base=PIN, set_count=1, out_right=True,
                       autopull=True, pull_thresh=16)
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_SET, 1 << PIN)      # idle level high (IR inactive) ...
    await b.write(A_PIN_OE, 1 << PIN)       # ... then drive it
    await b.start(1)
    words = []
    for addr, cmd in frames:
        words += [addr, cmd | ((cmd ^ 0xFF) << 8)]
    await b.send(0, words)
    left = sum(frame_ticks(a, c) for a, c in frames) * (DIV + 1)
    await b.run(left + CLK // 10)           # the frames still queued, then 100 ms idle

    out, prev = [], None
    for addr, cmd in frames:
        flg = "repeat" if (addr, cmd) == prev else "-"
        out.append(f"Protocol: NEC (2), Address 0x{addr:04x}, Command: 0x{cmd:04x}, Flags: {flg}")
        prev = (addr, cmd)
    return out
