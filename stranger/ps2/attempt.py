"""PS/2 device-to-host frames from PEMU firmware (ps2_device_tx.pasm).

PEMU plays the device (keyboard/mouse): it generates CLK and DATA, both open
drain on uio pins with the bench's pull-ups. The host only loads the program,
configures the engine and pushes random bytes; start bit, data bits, odd
parity (computed by the engine's CRC unit) and stop bit all come from the
firmware. sigrok's ps2 decoder shows each byte as "Data: xx" in its "word"
annotation."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402

DATA, CLK = 0, 1               # uio_out[0], uio_out[1] (open drain)
DIV = 249                      # 250 clocks = 5 us per tick, 16 ticks per bit
DECODER = "ps2"
CHANNELS = {"clk": CLK, "data": DATA}
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "word"

TICKS_PER_FRAME = 1 + 1 + 4 + 8 + 4 + 8 * 20 + 4 + 8 + 4 + 4 + 8 + 16


async def scenario(b, rng):
    data = [rng.randrange(256) for _ in range(16)]
    prog = assemble_file(os.path.join(HERE, "ps2_device_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=DATA, out_count=1, set_base=DATA,
                       set_count=1, side_base=CLK, out_right=True,
                       crc_out=True, crc_poly=0x8000)
    await b.setup(0, prog, 0, cfg)   # PIN_OUT = 0, PIN_OE = 0: both lines idle high
    await b.start(1)
    await b.send(0, data)
    await b.run(6 * TICKS_PER_FRAME * (DIV + 1))   # the last bytes still queued
    return [f"Data: {v:02x}" for v in data]
