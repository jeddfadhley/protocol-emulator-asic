"""seven_segment: a hex digit display driven by PEMU.

seg7_hex.pasm takes one hex digit (0-15) per TX FIFO word, looks up its
segment pattern in a jump table in the firmware, and drives all seven
segments A-G (pins 7-13, common cathode, 1 = lit) on one clock. Between
digits it shows "A only", which the decoder does not know (no annotation),
so repeated digits stay separate and the last digit is closed by a change.
The host only feeds the digits and sets the idle level of pin 7 (A).
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_OE, A_PIN_SET  # noqa: E402

BASE = 7                       # segment A = uio[7]; B..G = uo_out[0..5] (pins 8-13)
DECODER = "seven_segment"
CHANNELS = {s: BASE + k for k, s in enumerate("abcdefg")}
OPTIONS = {"polarity": "common-cathode", "show_unknown": "no"}
SAMPLERATE = 50e6
ANNOTATION = "decoded-digit"
TEXT = "0123456789AbCdEF"      # what the decoder names each digit's pattern
TICKS_PER_DIGIT = 40 + 8       # 32 + 8 display ticks, plus dispatch/table


async def scenario(b, rng):
    here = os.path.dirname(os.path.abspath(__file__))
    prog = assemble_file(os.path.join(here, "seg7_hex.pasm"))
    assert prog.labels["table"] == prog.defines["TBL"]
    digits = [rng.randrange(16) for _ in range(rng.randrange(24, 41))]
    cfg = EngineConfig(clkdiv=0, out_base=BASE, out_count=7)
    await b.setup(0, prog, 0, cfg)
    # Idle: segment A lit, B-G dark (an unknown pattern). Pin 7 is a uio pin
    # that reads high while released, so set its level before enabling it.
    await b.write(A_PIN_SET, 1 << BASE)
    await b.write(A_PIN_OE, 1 << BASE)
    await b.start(1)
    await b.send(0, digits)
    await b.run(6 * TICKS_PER_DIGIT)        # the digits still in the FIFO
    return [TEXT[d] for d in digits]
