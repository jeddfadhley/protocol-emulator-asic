"""I2S transmitter on PEMU, judged by sigrok's "i2s" decoder.

Firmware i2s_tx.pasm (engine 0) drives SCK (side-set), WS (side-set) and SD
(out pins). The host only loads it, sets the idle levels and feeds 16-bit
sample words alternately left and right."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_CLR, A_PIN_SET  # noqa: E402

SCK, WS, SD = 8, 9, 10         # uo_out[0..2]
DIV = 3                        # 4 clocks per tick, 8 clocks per bit
DECODER = "i2s"
CHANNELS = {"sck": SCK, "ws": WS, "sd": SD}
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "left"            # class 0; right samples are class "right"
STACK = ()

PAIRS = 16


async def scenario(b, rng):
    frames = [(rng.randrange(1 << 16), rng.randrange(1 << 16)) for _ in range(PAIRS)]
    prog = assemble_file(os.path.join(HERE, "i2s_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=SD, out_count=1, side_base=SCK, x=14)
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_CLR, (1 << SCK) | (1 << SD))
    await b.write(A_PIN_SET, 1 << WS)        # WS idles high, SCK low
    await b.start(1)
    words = [w for pair in frames for w in pair]
    await b.send(0, words)
    await b.run(40 * 8 * 4 * 4)              # let the FIFO drain
    return [f"Left channel: {l:08x}" for l, r in frames]
