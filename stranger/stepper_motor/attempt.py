"""stepper_motor: step/dir pulses from PEMU firmware (stepper.pasm).

Random moves (direction, step count, step rate) come from rng. The host
puts them in the packet RAM and DMA channel 0 feeds engine 0, so the
firmware never stalls and every step edge falls at a computable clock.
The decoder's "position" annotations (one per step, from the second step
on, showing the position before that step) are the checked messages."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_CLR            # noqa: E402

STEP, DIR = 8, 9               # uo_out[0], uo_out[1]
DIV = 0                        # one tick per clock
DECODER = "stepper_motor"
CHANNELS = {"step": STEP, "dir": DIR}
OPTIONS = {"unit": "steps"}
SAMPLERATE = 50e6
ANNOTATION = "position"


def plan(rng):
    """Random moves: (forward, steps, half-period H)."""
    return [(rng.randrange(2), rng.randint(1, 12), rng.randint(5, 400))
            for _ in range(rng.randint(10, 20))]


def expected(moves):
    """What the decoder shows: positions (the checked class) and speeds."""
    pos, positions, rises, t = 0, [], [], 0
    for fwd, n, h in moves:
        t += 4                              # pull, out, out, pull
        for _ in range(n):
            rises.append(t)
            t += 2 * h + 7
    first = True
    for fwd, n, h in moves:
        for _ in range(n):
            if not first:
                positions.append("%0.0f steps" % pos)
            first = False
            pos += 1 if fwd else -1
    speeds = ["%0.0f steps/s" % (SAMPLERATE / ((b - a) * (DIV + 1)))
              for a, b in zip(rises, rises[1:])]
    return positions, speeds, t * (DIV + 1)


async def scenario(b, rng):
    moves = plan(rng)
    words = []
    for fwd, n, h in moves:
        words += [((n - 1) << 1) | fwd, h]
    prog = assemble_file(os.path.join(HERE, "stepper.pasm"))
    cfg = EngineConfig(clkdiv=DIV, set_base=STEP, set_count=1,
                       out_base=DIR, out_count=1, out_right=True)
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_CLR, (1 << STEP) | (1 << DIR))   # STEP idles low
    await b.ram_write(0, words)
    await b.dma(0, 0, len(words))
    await b.start(1)
    positions, speeds, clocks = expected(moves)
    await b.run(clocks + 200)
    return positions
