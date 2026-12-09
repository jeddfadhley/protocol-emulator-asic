"""Parallel sync bus (sigrok "parallel"): 8 data lines plus a clock.

Firmware parallel_tx.pasm on engine 0 puts each byte on pins 0-7 (uio,
enabled as outputs by the host) and raises the clock on pin 8 (uo_out[0])
with side-set. The decoder samples D0-D7 on each rising clock edge and
shows each item as two lowercase hex digits. Each message is framed by the
active-low RST line (pin 9), which the firmware raises for the message and
drops after the last byte; that reset edge is what makes the decoder emit
the message's last item."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_OE             # noqa: E402

DATA0 = 0                      # D0..D7 on pins 0-7 (uio_out)
CLK = 8                        # uo_out[0]
DIV = 1                        # 2 clocks per tick
DECODER = "parallel"
NRST = 9                       # uo_out[1]: active-low reset/frame line
CHANNELS = {"clk": CLK, "rst": NRST, **{f"d{i}": DATA0 + i for i in range(8)}}
OPTIONS = {"clock_edge": "rising", "reset_polarity": "low-active"}
SAMPLERATE = 50e6
ANNOTATION = "item"


async def scenario(b, rng):
    msgs = [[rng.randrange(256) for _ in range(rng.randrange(1, 25))]
            for _ in range(rng.randrange(3, 6))]
    prog = assemble_file(os.path.join(os.path.dirname(__file__), "parallel_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=DATA0, out_count=8, side_base=CLK,
                       out_right=True)
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_OE, 0xFF)           # drive the uio data pins
    await b.start(1)
    want = []
    for data in msgs:
        await b.send(0, [len(data) - 1] + data)   # count word, then the bytes
        want += [f"{v:02x}" for v in data]
        await b.run(rng.randrange(50, 300))       # idle gap between messages
    await b.run(300)                              # let the FIFO drain
    return want
