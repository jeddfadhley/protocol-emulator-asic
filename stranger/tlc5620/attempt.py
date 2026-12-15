"""TLC5620 controller on PEMU engine 0.

The firmware (tlc5620.pasm) clocks out 11-bit commands (A1 A0 RNG D7..D0,
MSB first, data sampled on the CLK falling edge), then pulses LOAD low with
LDAC held low, so the decoder shows a "Setting DACx voltage to ..." update
for each command."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_SET            # noqa: E402

CLK, DATA, LOAD, LDAC = 8, 9, 10, 11       # uo_out[0..3]
DIV = 3                                     # 4 clocks per tick
DECODER = "tlc5620"
CHANNELS = {"clk": CLK, "data": DATA, "load": LOAD, "ldac": LDAC}
OPTIONS = {}                                # vref 3.3 V on every DAC (default)
SAMPLERATE = 50e6
ANNOTATION = "voltage-update"
VREF = 3.3


async def scenario(b, rng):
    cmds = [(rng.randrange(4), rng.randrange(2), rng.randrange(256))
            for _ in range(16)]
    prog = assemble_file(os.path.join(HERE, "tlc5620.pasm"))
    cfg = EngineConfig(clkdiv=DIV, side_base=CLK, out_base=DATA, out_count=1,
                       set_base=LOAD, set_count=2)
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_SET, 1 << LOAD)     # LOAD idles high, CLK/LDAC low
    await b.start(1)
    await b.send(0, [((a << 9) | (g << 8) | v) << 5 for a, g, v in cmds])
    await b.run(5 * 4 * 60)                 # up to 5 queued commands of ~50 ticks
    names = "ABCD"
    return ["Setting DAC%s voltage to %.2fV" % (names[a], VREF * (v / 256) * (1 + g))
            for a, g, v in cmds]
