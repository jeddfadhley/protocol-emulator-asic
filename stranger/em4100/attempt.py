"""EM4100 RFID tag transmitter on PEMU.

The firmware (em4100_tx.pasm) sends complete 64-bit EM4100 frames in
Manchester code: the 9-bit header, row parity, column parity (CRC unit as a
CRC-4 with polynomial x^4 + 1) and the stop bit are all made on chip. The
host only feeds the 40 data bits, one row (nibble) per TX FIFO word, with a
marker bit on the tenth row. sigrok's em4100 decoder must show each tag ID
in its "tag" annotations."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_SET            # noqa: E402

PIN = 8                        # uo_out[0]: always driven, low after reset
CLK = 50_000_000
COILFREQ = 125_000             # decoder defaults: 125 kHz coil, RF/64
DATARATE = 64
BIT_CLOCKS = CLK // COILFREQ * DATARATE      # 25,600 clocks per bit
TICKS_PER_HALF = 32                          # see em4100_tx.pasm
DIV = BIT_CLOCKS // (2 * TICKS_PER_HALF) - 1 # 399: 400 clocks per tick
FRAMES = 3

DECODER = "em4100"
CHANNELS = {"data": PIN}
OPTIONS = {"polarity": "active-high", "datarate": DATARATE, "coilfreq": COILFREQ}
SAMPLERATE = 50e6
ANNOTATION = "tag"


async def scenario(b, rng):
    tags = [rng.getrandbits(40) for _ in range(FRAMES)]
    prog = assemble_file(os.path.join(HERE, "em4100_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=PIN, out_count=1, set_base=PIN,
                       set_count=1, crc_out=True, crc_poly=0x1000)
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_SET, 1 << PIN)      # the line idles high
    await b.start(1)                        # waits at its first pull
    await b.run(2 * BIT_CLOCKS)             # idle: the decoder needs one long
                                            # level before the first header
    words = []
    for tag in tags:
        for row in range(10):
            nib = (tag >> (4 * (9 - row))) & 0xF
            words.append(nib << 12 | (1 << 10 if row == 9 else 0))
    await b.send(0, words, polls=10_000_000)
    # The last words are still in the FIFO: up to 5 rows, the trailer
    # and the tail bit.
    await b.run((5 * 5 + 5 + 4) * BIT_CLOCKS)
    return [f"Tag: {t:010X}" for t in tags]
