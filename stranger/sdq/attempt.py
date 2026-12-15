"""SDQ (sigrok "sdq") controller-side transmitter on PEMU.

Each message is a break followed by 1-8 random bytes. The firmware
(sdq_tx.pasm) makes every pulse; the host only packs each byte as
(byte << 1) | break_flag and pushes it to the TX FIFO."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_SET            # noqa: E402

PIN = 12                       # uo_out[4]
DIV = 24                       # 25 clocks per tick, 20 ticks per bit
DECODER = "sdq"
CHANNELS = {"sdq": PIN}
OPTIONS = {"bitrate": 100_000}  # 50 MHz / (25 * 20)
SAMPLERATE = 50e6
ANNOTATION = "byte"


async def scenario(b, rng):
    msgs = [[rng.randrange(256) for _ in range(rng.randint(1, 8))]
            for _ in range(rng.randint(3, 6))]
    prog = assemble_file(os.path.join(os.path.dirname(__file__), "sdq_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, set_base=PIN, set_count=1, out_base=PIN,
                       out_right=True, autopull=True, pull_thresh=9)
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_SET, 1 << PIN)      # the line idles high
    await b.run(200)
    await b.start(1)
    words = []
    for m in msgs:
        words += [(v << 1) | (i == 0) for i, v in enumerate(m)]
    await b.send(0, words)
    await b.run(6 * 25 * 20 * 30)           # up to 5 queued bytes + breaks, 30 bit times each
    return [f"Byte: 0x{v:02x}" for m in msgs for v in m]
