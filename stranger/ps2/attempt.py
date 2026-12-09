"""PS/2 device-to-host frames from PEMU engine 0 (ps2_dev_tx.pasm).

CLK on pin 8 (uo_out[0], side-set), DATA on pin 9 (uo_out[1], out/set).
The firmware generates start, data, odd parity (CRC unit) and stop bits and
the clock; the host only loads the program, sets idle levels and pushes bytes."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_SET            # noqa: E402

CLK, DATA = 8, 9
DIV = 999                      # tick = 1000 clocks = 20 us; bit = 4 ticks = 80 us (12.5 kHz)
DECODER = "ps2"
CHANNELS = {"clk": CLK, "data": DATA}
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "word"
NBYTES = 16


async def scenario(b, rng):
    data = [rng.randrange(256) for _ in range(NBYTES)]
    prog = assemble_file(os.path.join(os.path.dirname(__file__), "ps2_dev_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=DATA, set_base=DATA, set_count=1,
                       side_base=CLK, out_right=True, x=0x8000,
                       crc_poly=0x8000, crc_out=True)
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_SET, (1 << CLK) | (1 << DATA))   # both lines idle high
    await b.run(2000)
    await b.start(1)
    await b.send(0, data)
    await b.run(5 * 12 * 4 * (DIV + 1))     # the last bytes still in the FIFO
    return [f"Data: {v:02x}" for v in data]
