"""An example attempt, to show the format. Round 3 gives it to the uart
agent in place of example_uart (which is the UART answer itself).

It sends random bytes with the shipped spi_master program (SPI mode 0) and
expects sigrok's SPI decoder to show each byte as hex in the "mosi-data"
annotations. The SPI device on the other side (sw/pemu/periph.py,
SpiSlave) is the stimulus: it answers each byte with a random byte."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_CLR, A_PIN_OE, A_PIN_SET   # noqa: E402
from pemu.periph import SpiSlave            # noqa: E402

SCK, MOSI, MISO, CS = 0, 1, 2, 3            # uio[0..3]
DIV = 3                                     # SCK = 50 MHz / (4 * 4) = 3.125 MHz
DECODER = "spi"
CHANNELS = {"clk": SCK, "mosi": MOSI, "miso": MISO, "cs": CS}
OPTIONS = {"cpol": 0, "cpha": 0}
SAMPLERATE = 50e6
ANNOTATION = "mosi-data"


async def scenario(b, rng):
    data = [rng.randrange(256) for _ in range(12)]
    replies = [rng.randrange(256) for _ in range(12)]
    b.gpio(SpiSlave(SCK, MOSI, MISO, CS, responses=replies))
    prog = assemble_file(os.path.join(os.path.dirname(__file__), "..", "..", "sw",
                                      "programs", "spi_master.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=MOSI, in_base=MISO, side_base=SCK,
                       autopull=True, autopush=True, push_thresh=8, pull_thresh=8)
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_SET, 1 << CS)                       # CS idles high
    await b.write(A_PIN_OE, (1 << SCK) | (1 << MOSI) | (1 << CS))
    await b.start(1)
    await b.write(A_PIN_CLR, 1 << CS)                       # select the device
    got = []
    for x in data:                  # the RX FIFO holds 4 words: read as we go
        await b.send(0, [x << 8])                           # bytes left-aligned
        got += await b.drain(0, 1)                          # the device's answer
    await b.write(A_PIN_SET, 1 << CS)
    assert got == replies, got
    return [f"{v:02X}" for v in data]
