"""I2C controller (write transfers) on PEMU, read by sigrok's "i2c" decoder.

Firmware: stranger/i2c/i2c_tx.pasm on engine 0. SDA = uio pin 0, SCL = uio
pin 1, both open drain (the bench's GPIO pins have pull-ups). A 24C02-style
target model from sw/pemu/periph.py sits on the bus and ACKs its address,
so the ACK slots carry a real target's answer. Messages come from rng:
transfers to the target's address (or, sometimes, to another address,
which nobody ACKs), some with a repeated START and a second address.
The decoder must show every data byte as "Data write: XX"."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.periph import I2cTarget           # noqa: E402

SDA, SCL = 0, 1
DIV = 24                       # 25 clocks per tick (0.5 us at 50 MHz); 6 ticks per bit
DECODER = "i2c"
CHANNELS = {"scl": SCL, "sda": SDA}
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "data-write"


def word(byte, start=False, stop=False):
    return int(start) << 15 | (byte & 0xFF) << 7 | int(stop) << 6


def seven_bit(rng):
    # 7-bit addresses; 0x78-0x7F are reserved (11110xx is the 10-bit prefix)
    return rng.randrange(0x08, 0x78)


async def scenario(b, rng):
    target_addr = seven_bit(rng)
    target = b.gpio(I2cTarget(sda=SDA, scl=SCL, address=target_addr))
    prog = assemble_file(os.path.join(HERE, "i2c_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=SDA, set_base=SDA, set_count=1,
                       side_base=SCL, in_base=SDA)
    await b.setup(0, prog, 0, cfg)        # PIN_OUT stays 0: open drain via pindirs
    await b.start(1)

    words, want = [], []
    for _ in range(rng.randrange(6, 11)):            # transfers
        segments = 2 if rng.random() < 0.3 else 1    # with a repeated START
        for s in range(segments):
            addr = target_addr if rng.random() < 0.7 else seven_bit(rng)
            data = [rng.randrange(256) for _ in range(rng.randrange(1, 7))]
            last = s == segments - 1
            words.append(word(addr << 1, start=True))          # R/W = 0: write
            for i, v in enumerate(data):
                words.append(word(v, stop=last and i == len(data) - 1))
            want += [f"Data write: {v:02X}" for v in data]

    for w in words:
        await b.send(0, [w])
        while ((await b.status(0)) >> 8) & 7:            # keep the RX FIFO (ACKs) drained
            await b.pop(0)
    # let the last words leave the FIFO and the final STOP finish
    for _ in range(200):
        await b.run(500)
        st = await b.status(0)
        if (st >> 5) & 7 == 0 and st & 0x1F == 0 and not (st >> 15) & 1 and st & (1 << 11):
            break
    await b.run(500)
    return want
