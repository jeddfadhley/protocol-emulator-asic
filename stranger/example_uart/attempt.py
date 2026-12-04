"""An example attempt, to show the format (UART is not in the pool).

It sends random bytes with the shipped uart_tx program and expects sigrok's
UART decoder to show each byte as hex in the "tx-data" annotations."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_SET            # noqa: E402

PIN = 12                       # uo_out[4]
DIV = 3                        # 4 clocks per tick, 8 ticks per bit
DECODER = "uart"
CHANNELS = {"tx": PIN}
OPTIONS = {"baudrate": 50_000_000 // (8 * (DIV + 1))}
SAMPLERATE = 50e6
ANNOTATION = "tx-data"


async def scenario(b, rng):
    data = [rng.randrange(256) for _ in range(12)]
    prog = assemble_file(os.path.join(os.path.dirname(__file__), "..", "..", "sw",
                                      "programs", "uart_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=PIN, set_base=PIN, set_count=1,
                       out_right=True, x=7)
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_SET, 1 << PIN)      # the line idles high
    await b.start(1)
    await b.send(0, data)
    await b.run(5 * 10 * 32)                # the last bytes still in the FIFO
    return [f"{v:02X}" for v in data]
