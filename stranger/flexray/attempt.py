"""FlexRay static frames, sent by PEMU firmware, read by sigrok's flexray decoder.

Engine 0 (flexray_tx.pasm) drives the bus (pin 0, NRZ, 10 Mbit/s) and makes
the 24-bit frame CRC with the chip's CRC unit; engine 1 (flexray_hcrc.pasm)
makes the 11-bit header CRC with its own CRC unit and hands it to engine 0
on pins 1-11 (loopback mode). The host only packs the rng's header fields
and payload into FIFO words; it computes no CRC.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_SET, A_PIN_OE, A_FLAG_SET   # noqa: E402

PIN = 0                        # uio[0]; released it is pulled up (idle high)
DECODER = "flexray"
CHANNELS = {"channel": PIN}
OPTIONS = {"channel_type": "A", "bitrate": 10_000_000}
SAMPLERATE = 50e6              # 5 clocks per bit, CLKDIV = 0
ANNOTATION = "data-byte"

N_FRAMES = 8


def make_frames(rng):
    frames = []
    for _ in range(N_FRAMES):
        sync = rng.randrange(2)
        frames.append(dict(
            ppi=rng.randrange(2),
            sync=sync,
            startup=sync & rng.randrange(2),     # startup frames are sync frames
            id=rng.randrange(1, 2048),
            cycle=rng.randrange(64),
            payload=[rng.randrange(256) for _ in range(2 * rng.randrange(0, 41))],
        ))
    return frames


def words(f):
    n = len(f["payload"]) // 2
    hdr = (0 << 15) | (f["ppi"] << 14) | (1 << 13) | (f["sync"] << 12) \
        | (f["startup"] << 11) | f["id"]                 # NF = 1: data frame
    pay = [f["payload"][2 * i] << 8 | f["payload"][2 * i + 1] for i in range(n)]
    e0 = [n << 9, hdr, f["cycle"] << 8] + pay
    e1 = [hdr, n << 9]
    return e0, e1


async def scenario(b, rng):
    frames = make_frames(rng)
    tx = assemble_file(os.path.join(HERE, "flexray_tx.pasm"))
    hc = assemble_file(os.path.join(HERE, "flexray_hcrc.pasm"))
    cfg0 = EngineConfig(clkdiv=0, out_base=PIN, set_base=PIN, set_count=1, in_base=3,
                        pull_thresh=8, crc_out=True, crc32=True,
                        crc_poly=0x5D6D, crc_poly_x=0xCB00, y=0xE636)
    cfg1 = EngineConfig(clkdiv=0, out_base=1, crc_out=True, crc_poly=0x385 << 5,
                        crc_init=0x01A << 5, y=0x01A << 5)
    await b.setup(0, tx, 0, cfg0)
    await b.setup(1, hc, 0, cfg1)
    await b.write(A_PIN_SET, 1 << PIN)       # bus idles high (recessive) ...
    await b.write(A_PIN_OE, 0xFF)            # ... and pins 1-7 carry the HCRC
    await b.write(A_FLAG_SET, 1 << 1)        # engine 1 may publish the first HCRC
    await b.start(3, loopback=True)
    for f in frames:
        e0, e1 = words(f)
        await b.send(1, e1)
        await b.send(0, e0)
    await b.run(5 * 400)                      # the last frame and its idle delimiter
    want = []
    for f in frames:
        want += [f"Data byte {i}: 0x{v:02x}" for i, v in enumerate(f["payload"])]
    return want
