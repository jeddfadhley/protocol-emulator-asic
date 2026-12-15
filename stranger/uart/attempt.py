"""UART (8N1, LSB first, 115200 baud) transmitted by PEMU firmware.

The firmware stranger/uart/uart_tx.pasm makes every bit (start, 8 data,
stop) on engine 0; the host only configures the engine, sets the TX pin's
idle level (high) and pushes one byte per TX FIFO word. sigrok's uart
decoder reads the TX line and must show each byte, in hex, in its
"tx-data" annotations."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_OE, A_PIN_SET  # noqa: E402

TX = 0                                      # uio[0]
BAUD = 115200
CLK = 50_000_000
TICKS_PER_BIT = 8
DIV = round(CLK / (TICKS_PER_BIT * BAUD)) - 1   # 53: 432 clocks/bit = 115741 baud (+0.47%)
BIT_CLOCKS = TICKS_PER_BIT * (DIV + 1)
DECODER = "uart"
CHANNELS = {"tx": TX}
OPTIONS = {"baudrate": BAUD, "data_bits": 8, "parity": "none", "stop_bits": 1.0,
           "bit_order": "lsb-first", "format": "hex"}
SAMPLERATE = 50e6
ANNOTATION = "tx-data"


async def scenario(b, rng):
    n = rng.randint(16, 32)
    data = [rng.randrange(256) for _ in range(n)]
    prog = assemble_file(os.path.join(HERE, "uart_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=TX, out_count=1, set_base=TX, set_count=1,
                       out_right=True)
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_SET, 1 << TX)       # idle high, written before OE (glitch-free)
    await b.run(2)
    await b.write(A_PIN_OE, 1 << TX)
    await b.run(4 * BIT_CLOCKS)             # a few idle bit times before the first frame
    await b.start(1)
    await b.send(0, data)                   # one byte per word, in bits 7..0
    # Wait until the FIFO is empty and the engine is stalled on its pull
    # (the last stop bit is then on the line), then idle a little longer.
    for _ in range(100_000):
        st = await b.status(0)
        if ((st >> 5) & 7) == 0 and (st >> 11) & 1:
            break
    else:
        raise TimeoutError("engine never finished sending")
    await b.run(3 * BIT_CLOCKS)
    return [f"{v:02X}" for v in data]
