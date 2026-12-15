"""Digital caliper (sigrok "caliper") transmitter on PEMU.

caliper_tx.pasm (engine 0) clocks out 24-bit packets: CLK on pin 8 (side-set),
DATA on pin 9. The host only feeds two words per packet: the 16-bit value
and the flag byte (bit 4 = negative, bit 7 = inch). The expected texts are
computed with the decoder's own formatting rule ({number}{unit})."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402

CLK, DATA = 8, 9               # uo_out[0], uo_out[1]
DIV = 49                       # 1 us per tick at 50 MHz, 6 us per bit
DECODER = "caliper"
CHANNELS = {"clk": CLK, "data": DATA}
OPTIONS = {}                   # defaults: timeout 10 ms, unit keep, changes no
SAMPLERATE = 50e6
ANNOTATION = "measurement"
N = 16


def expected(value, flags):
    """What the content means: value/100 mm, or value/2000 in, signed."""
    number = -value if flags & 0x10 else value
    if flags & 0x80:
        return f"{number / 2000}in"
    return f"{number / 100}mm"


async def scenario(b, rng):
    msgs = []
    for _ in range(N):
        value = rng.randrange(1 << 16)
        flags = (0x10 if rng.random() < 0.5 else 0) | (0x80 if rng.random() < 0.5 else 0)
        msgs.append((value, flags))
    prog = assemble_file(os.path.join(os.path.dirname(__file__), "caliper_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, side_base=CLK, out_base=DATA, out_count=1,
                       out_right=True)
    await b.setup(0, prog, 0, cfg)
    await b.start(1)
    words = [w for v, f in msgs for w in (v, f)]
    await b.send(0, words)
    await b.run(3 * 26 * 6 * (DIV + 1))     # up to two packets still queued
    return [expected(v, f) for v, f in msgs]
