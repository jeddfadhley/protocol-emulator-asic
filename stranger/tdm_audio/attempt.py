"""TDM audio transmitter on PEMU engine 0.

The firmware (tdm_tx.pasm) drives bit clock, frame sync and data. Each frame
carries one 16-bit slot, which sigrok's tdm_audio decoder reports as
"Channel 1: xxxx" in annotation class "ch1". The host only pushes the
samples into the TX FIFO."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402

DATA, BCLK, FS = 8, 9, 10                   # uo_out[0..2], always driven
DIV = 3                                     # 4 clocks per tick, 8 per bit: 6.25 MHz BCLK
DECODER = "tdm_audio"
CHANNELS = {"clock": BCLK, "frame": FS, "data": DATA}
OPTIONS = {"bps": 16, "edge": "rising"}
SAMPLERATE = 50e6
ANNOTATION = "ch1"
N = 40


async def scenario(b, rng):
    samples = [rng.randrange(1 << 16) for _ in range(N)]
    prog = assemble_file(os.path.join(HERE, "tdm_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=DATA, out_count=1, side_base=BCLK,
                       out_right=False)
    await b.setup(0, prog, 0, cfg)
    await b.start(1)
    await b.send(0, samples)
    await b.run(6 * 35 * (DIV + 1))          # drain the FIFO and the OSR
    return [f"Channel 1: {v:04x}" for v in samples]
