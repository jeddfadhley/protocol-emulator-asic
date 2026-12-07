"""XY2-100 transmitter on PEMU: 16-bit position frames.

Firmware xy2_tx.pasm (engine 0) makes CLK, SYNC, DATA and the parity bit;
the host only pushes one 16-bit position per frame into the TX FIFO."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402

DATA, CLK, SYNC = 8, 9, 10     # uo_out[0..2], always driven
DIV = 2                        # 3 clocks/tick, 4 ticks/half bit: 24 clocks/bit (~2.08 MHz)
DECODER = "xy2-100"
CHANNELS = {"clk": CLK, "sync": SYNC, "data": DATA}
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "position"
N = 24


async def scenario(b, rng):
    pos = [rng.randrange(65536) for _ in range(N)]
    prog = assemble_file(os.path.join(HERE, "xy2_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=DATA, out_count=1, set_base=DATA, set_count=1,
                       side_base=CLK, crc_out=True, crc_poly=0x8000)
    await b.setup(0, prog, 0, cfg)
    await b.start(1)
    await b.send(0, pos)
    await b.run(6 * 20 * 24 * 3)            # the last frames still in the FIFO
    return [str(p - 65536 if p >= 32768 else p) for p in pos]
