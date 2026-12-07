"""USB Power Delivery (BMC on CC1) sent by PEMU firmware.

pd_tx.pasm does the whole line coding on engine 0: preamble, SOP, 4b5b,
CRC-32 (on-chip CRC unit), EOP and BMC at 297.6 kbit/s. The host only puts
each message's 16-bit words (header, then every data object low half first)
in the packet RAM, starts DMA channel 0 with the word count, and waits for
flag 0 (packet sent). Messages are data messages with 1-7 random data
objects and a random header (its object-count field set to match); the
decoder's "data" annotations show each object as "[i]xxxxxxxx", and its CRC
check (a warning otherwise) covers the header too."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_CLR, A_FLAGS, A_FLAG_CLR   # noqa: E402

PIN = 8                        # uo_out[0]: CC1
DIV = 3                        # 4 clocks a tick, 21 ticks a UI, 168 clocks a bit
DECODER = "usb_power_delivery"
CHANNELS = {"cc1": PIN}
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "data"
MESSAGES = 10

RETURNS = {"r_sop2": 0, "r_sop3": 4, "r_sop4": 8, "r_eop": 12,
           "r_crc2": 20, "r_crc1": 25, "r_data": 29}


def program():
    prog = assemble_file(os.path.join(HERE, "pd_tx.pasm"))
    for name, rel in RETURNS.items():          # return addresses (set y, imm)
        assert prog.labels[name] == 64 + rel, (name, prog.labels[name])
    assert prog.labels["emit"] < 32 and len(prog.code) <= 192
    return prog


async def scenario(b, rng):
    prog = program()
    cfg = EngineConfig(clkdiv=DIV, out_base=PIN, out_count=1, set_base=PIN, set_count=1,
                       in_base=PIN, out_right=True, pull_thresh=16,
                       crc_out=True, crc32=True, crc_fcs=True,
                       crc_poly=0x04C1, crc_poly_x=0x1DB7)
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_CLR, 1 << PIN)        # CC idles low
    await b.start(1, loopback=True)           # loopback: the engine reads its own CC level
    await b.run(2000)
    want = []
    for _ in range(MESSAGES):
        n = rng.randint(1, 7)
        header = (rng.randrange(1 << 16) & ~(7 << 12)) | n << 12
        objs = [rng.randrange(1 << 32) for _ in range(n)]
        words = [header]
        for o in objs:
            words += [o & 0xFFFF, o >> 16]
        await b.ram_write(0, words)
        await b.dma(0, 0, len(words))
        while not (await b.read(A_FLAGS, pop=False)) & 1:
            await b.run(2000)
        await b.write(A_FLAG_CLR, 1)
        await b.run(3000)
        want += [f"[{i}]{o:08x}" for i, o in enumerate(objs)]
    await b.run(120_000)                      # the decoder ends a packet after 1 ms idle
    return want
