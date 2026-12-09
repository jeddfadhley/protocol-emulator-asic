"""numbers_and_state: a clocked 14-bit parallel bus, decoded as signed numbers.

PEMU engine 0 runs parallel_tx.pasm: each word from the host goes out on
pins 0-13 (bit0..bit13) and a side-set clock on pin 14 rises one tick later.
The decoder samples the bus on every rising clock edge and annotates each
*change* of the bus state ("Numbers and State": a state is reported when the
next, different state begins). Hence:
  - before the chip is configured, pins 0-7 are released and read high
    (pulled up) while pins 8-13 are low: the bus's power-up state is 0x00FF,
    and that is the first state the decoder reports (as 255);
  - a word equal to the one before it is the same state (merged);
  - a final idle word 0 ends the last data state so it is reported.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_OE             # noqa: E402

BITS = 14
CLK = 14
DIV = 1                        # 2 clocks per tick, 3 ticks per word
DECODER = "numbers_and_state"
CHANNELS = {"clk": CLK, **{f"bit{i}": i for i in range(BITS)}}
OPTIONS = {"clkedge": "rising", "count": BITS, "interp": "signed"}
SAMPLERATE = 50e6
ANNOTATION = "number"
N = 48
POWERUP = 0x00FF                # released uio pins 0-7 read high


def _states(seq):
    """What the decoder reports for a sequence of bus states: runs of equal
    states collapse, and the last state is never closed, so not reported."""
    out = []
    for v in seq:
        if not out or out[-1] != v:
            out.append(v)
    return out[:-1]


async def scenario(b, rng):
    lo, hi = -(1 << (BITS - 1)), 1 << (BITS - 1)
    values = [rng.randrange(lo, hi) for _ in range(N)]
    prog = assemble_file(os.path.join(os.path.dirname(__file__), "parallel_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=0, out_count=BITS, side_base=CLK,
                       out_right=True)
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_OE, 0x00FF)        # drive uio pins 0-7 (8-14 always driven)
    await b.start(1)
    mask = (1 << BITS) - 1
    await b.send(0, [v & mask for v in values] + [0])   # final 0: back to idle
    await b.run(200)
    return [str(v) for v in _states([POWERUP] + values + [0])]
