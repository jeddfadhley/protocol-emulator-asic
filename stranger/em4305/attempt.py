"""EM4305 reader->tag commands (Login, Write word, Protect, Disable) for
sigrok's em4305 decoder.

Engine 0 (em4305_mod.pasm) makes the 125 kHz carrier on PIN and cuts it
for the gaps; engine 1 (em4305_enc.pasm) builds each frame (FFS, leading 0,
command, address, data, row and column parities, stop bit) and tells engine 0
bit by bit, through event flags, where the gaps go. The host only pushes the
command, the address and the data bytes, in wire order.

The decoder's "Address" annotation class carries the message: "Addr: n" for
Write word, then "Data: XX" for each of the four data bytes."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402

PIN = 8                        # uo_out[0]
DECODER = "em4305"
CHANNELS = {"data": PIN}
# One "1" bit is 16 field clocks of carrier here (the decoder's default is
# 32): the decoder ends a frame after 300 fc without a gap (hard-coded), and a
# frame with random data can hold 16 ones in a row. See NOTES.md.
OPTIONS = {"w_one_max": 16}
SAMPLERATE = 50e6              # 400 clocks per 125 kHz field clock
ANNOTATION = "address"

CMDS = {"Login": 1, "Write word": 2, "Disable": 5, "Protect": 6}
N_MESSAGES = 8


def header(cmd, addr=None):
    """Header word: [15:13] the 3 command bits (as the decoder reads them,
    MSB first), [12] has_addr, [11:6] the 6-bit address LSB first."""
    w = cmd << 13
    if addr is not None:
        w |= 1 << 12
        for i in range(6):
            w |= ((addr >> i) & 1) << (11 - i)
    return w


async def scenario(b, rng):
    mod = assemble_file(os.path.join(HERE, "em4305_mod.pasm"))
    enc = assemble_file(os.path.join(HERE, "em4305_enc.pasm"))
    await b.setup(0, mod, 0, EngineConfig(clkdiv=19, side_base=PIN))
    await b.setup(1, enc, 0, EngineConfig(clkdiv=0, crc_out=True, crc_poly=0x0100,
                                          pull_thresh=8))
    await b.start(3)

    want = []
    words = []
    for _ in range(N_MESSAGES):
        name = rng.choice(sorted(CMDS))
        data = [rng.randrange(256) for _ in range(4)]
        if name == "Write word":
            addr = rng.randrange(16)
            words.append(header(CMDS[name], addr))
            want.append(f"Addr: {addr}")
        else:
            words.append(header(CMDS[name]))
        words += [d << 8 for d in data]
        want += [f"Data: {d:X}" for d in data]

    await b.send(1, words, polls=10_000_000)
    # Wait until the encoder has taken the last word, then for the rest of
    # that frame (at most 18 bits of 71 half periods) and 20 idle slots, so the
    # decoder sees the frame end.
    while (await b.status(1)) >> 5 & 7:
        await b.run(2000)
    await b.run(18 * 71 * 200 + 22 * 32 * 200)
    return want
