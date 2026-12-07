"""RC-6 mode 0 transmitter on PEMU (firmware rc6_tx.pasm on engine 0).

Each frame has a random toggle bit, 8-bit address and 8-bit command from
rng; the decoder's "command" annotation ("Data: XX") must show each
command in order. The host only pushes two words per frame; leader,
Manchester coding, the double-width toggle bit and all timing are done by
the firmware."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402

PIN = 12                       # uo_out[4], low after reset: idle = no IR
DIV = 1388                     # 1389 clocks per tick, 16 ticks per half bit
DECODER = "ir_rc6"
CHANNELS = {"ir": PIN}
OPTIONS = {"polarity": "active-high"}
SAMPLERATE = 50e6
ANNOTATION = "command"
FRAMES = 8
CLOCKS_PER_FRAME = 72 * 16 * (DIV + 1)      # 52T frame + 20T gap


async def scenario(b, rng):
    prog = assemble_file(os.path.join(HERE, "rc6_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=PIN, set_base=PIN, set_count=1,
                       out_count=1, pull_thresh=16)
    await b.setup(0, prog, 0, cfg)
    await b.start(1)
    want = []
    mode = 0
    for _ in range(FRAMES):
        toggle = rng.randrange(2)
        addr = rng.randrange(256)
        cmd = rng.randrange(256)
        a = toggle << 15 | 1 << 3 | mode     # start bit 1, mode 0
        # Push the pair back to back once the TX FIFO has room for both,
        # so the firmware's second pull never waits.
        while ((await b.status(0)) >> 5) & 7 > 2:
            await b.run(5000)
        await b.push(0, a)
        await b.push(0, addr << 8 | cmd)
        want.append(f"Data: {cmd:02X}")
    # The last frame is pulled once the FIFO is empty; let it and its gap
    # finish (the decoder closes a frame after 6T without an edge).
    while ((await b.status(0)) >> 5) & 7:
        await b.run(5000)
    await b.run(CLOCKS_PER_FRAME + 20 * 16 * (DIV + 1))
    return want
