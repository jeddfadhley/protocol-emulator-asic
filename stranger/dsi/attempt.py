"""DSI (Digital Serial Interface) lighting frames from PEMU.

Engine 0 runs dsi_tx.pasm, which sends each byte as a DSI frame (start bit,
8 Manchester data bits MSB first, stop = line idle high). sigrok's "dsi"
decoder (polarity active-low: line idles high) shows each frame in the
"raw" annotation class as "Startbit: 0" then "Data: XX".
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_SET            # noqa: E402

PIN = 12                       # uo_out[4]
DIV = 2603                     # 2604 clocks per tick, 16 ticks per half bit
DECODER = "dsi"
CHANNELS = {"dsi": PIN}
OPTIONS = {"polarity": "active-low"}
SAMPLERATE = 50e6
ANNOTATION = "raw"
N = 8
FRAME_CLOCKS = (16 * 18 + 17 + 8 * 16 + 4) * (DIV + 1)


async def scenario(b, rng):
    data = [rng.randrange(256) for _ in range(N)]
    prog = assemble_file(os.path.join(os.path.dirname(__file__), "dsi_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=PIN, out_count=1, set_base=PIN,
                       set_count=1)
    await b.write(A_PIN_SET, 1 << PIN)      # the line idles high
    await b.run(5 * 16 * (DIV + 1))         # idle 5 Te first: the decoder sees the
                                            # line low from reset as a short frame
    await b.setup(0, prog, 0, cfg)
    await b.start(1)
    for i, d in enumerate(data):
        if i >= 4:                          # the FIFO holds 4 words: wait a frame
            await b.run(FRAME_CLOCKS)
        await b.send(0, [d << 8])
    await b.run(5 * FRAME_CLOCKS)           # the last frames still in the FIFO
    out = []
    for d in data:
        out += ["Startbit: 0", "Data: %02X" % d]
    return out
