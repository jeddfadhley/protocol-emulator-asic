"""SPI controller (transmit side) on PEMU, decoded by sigrok's "spi" decoder.

Firmware stranger/spi/spi_tx.pasm drives SCK, CS# (side-set) and MOSI.
Mode 0, MSB first, 8-bit words. Each message is one CS# transfer of 1-16
random bytes; the decoder's "mosi-data" annotations show each byte as hex."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_SET            # noqa: E402

SCK, CS, MOSI = 8, 9, 10       # uo_out[0..2], always driven
DIV = 2                        # 3 clocks per tick, 2 ticks per bit: 8.33 MHz SCK
DECODER = "spi"
CHANNELS = {"clk": SCK, "mosi": MOSI, "cs": CS}
OPTIONS = {"cpol": 0, "cpha": 0, "bitorder": "msb-first", "wordsize": 8,
           "cs_polarity": "active-low"}
SAMPLERATE = 50e6
ANNOTATION = "mosi-data"


def words_for(msg):
    """Host framing only: bit count - 1, then the bytes two per word, MSB first."""
    out = [8 * len(msg) - 1]
    padded = list(msg) + ([0] if len(msg) % 2 else [])
    out += [(padded[i] << 8) | padded[i + 1] for i in range(0, len(padded), 2)]
    return out


async def scenario(b, rng):
    prog = assemble_file(os.path.join(HERE, "spi_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=MOSI, side_base=SCK,
                       autopull=True, pull_thresh=16)
    await b.write(A_PIN_SET, 1 << CS)       # CS# idles high before the engine runs
    await b.setup(0, prog, 0, cfg)
    await b.start(1)
    want = []
    for _ in range(8):
        msg = [rng.randrange(256) for _ in range(rng.randint(1, 16))]
        await b.send(0, words_for(msg))
        want += [f"{v:02X}" for v in msg]
    await b.run(16 * 8 * 2 * (DIV + 1) + 200)   # let the last transfer finish
    return want
