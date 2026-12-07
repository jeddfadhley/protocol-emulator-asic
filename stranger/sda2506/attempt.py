"""SDA 2506-5 EEPROM controller on PEMU (sigrok decoder "sda2506").

Engine 0 runs sda2506_tx.pasm: it clocks out a 16-bit command (data byte
LSB first, 7-bit address LSB first, control bit CB last) on CLK/DATA while
CE is high, then pulses CE low; DATA at the CE fall picks write (0) or
erase (1). CB = 0 is a read command. The decoder's "cmd" annotation shows
"Write to AA: DD", "Erase: AA" or "read"."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_SET            # noqa: E402

CLK, DATA, CE = 8, 9, 10                    # uo_out[0..2], always driven
DIV = 4                                     # 5 clocks per tick
DECODER = "sda2506"
CHANNELS = {"clk": CLK, "d": DATA, "ce": CE}
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "cmd"
CLOCKS_PER_CMD = (2 + 16 * 8 + 1 + 4 + 16 + 16 + 4) * (DIV + 1)


async def scenario(b, rng):
    prog = assemble_file(os.path.join(os.path.dirname(__file__), "sda2506_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, side_base=CLK, out_base=DATA, out_count=1,
                       set_base=CE, set_count=1, out_right=True)
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_SET, 1 << CE)       # CE idles high (command mode), CLK low
    await b.start(1)
    await b.run(50)
    want, words = [], []
    for _ in range(16):
        kind = rng.choice(("write", "write", "erase", "read"))
        addr = rng.randrange(128)
        if kind == "write":
            data = rng.randrange(256)
            words += [data | addr << 8 | 1 << 15, 0]
            want.append(f"Write to {addr:02X}: {data:02X}")
        elif kind == "erase":
            words += [addr << 8 | 1 << 15, 1]
            want.append(f"Erase: {addr:02X}")
        else:
            words += [addr << 8, 0]
            want.append("read")
    await b.send(0, words)
    await b.run(4 * CLOCKS_PER_CMD)         # the commands still in the FIFO
    return want
