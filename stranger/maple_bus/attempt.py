"""Maple bus (SEGA Dreamcast) transmitter on PEMU.

maple_tx.pasm drives SDCKA (pin 8) and SDCKB (pin 9): start pattern, the
frame bytes in the two-phase bit pairs, the XOR checksum (computed on chip by
the CRC unit) and the end pattern. The host only feeds the frame bytes
(size, source AP, destination AP, command, 4*size data bytes), packed two
per 16-bit word, high byte first.

The decoder reports each field in its own annotation class (size, source,
dest, command, data, checksum); the judge compares one class, "data". A
wrong checksum or length would raise "checksum-error"/"size-error", which
the judge also rejects.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_SET            # noqa: E402

PIN_A = 8                      # SDCKA, uo_out[0]
PIN_B = 9                      # SDCKB, uo_out[1]
DIV = 4                        # 5 clocks per tick (100 ns at 50 MHz)
DECODER = "maple_bus"
CHANNELS = {"sdcka": PIN_A, "sdckb": PIN_B}
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "data"


def make_frames(rng, count=6):
    frames = []
    for _ in range(count):
        n = rng.randrange(0, 9)                     # data words of 4 bytes
        hdr = [n, rng.randrange(256), rng.randrange(256), rng.randrange(256)]
        data = [rng.randrange(256) for _ in range(4 * n)]
        frames.append((hdr, data))
    return frames


def expected(frames):
    """All decoder texts per class (for local checks); the judge uses 'data'."""
    out = {k: [] for k in ("size", "source", "dest", "command", "data", "checksum")}
    names = {"size": "Size", "source": "SrcAP", "dest": "DstAP", "command": "Cmd"}
    for hdr, data in frames:
        for k, v in zip(("size", "source", "dest", "command"), hdr):
            out[k].append(f"{names[k]}: {v:02X}")
        out["data"] += [f"Data: {v:02X}" for v in data]
        ck = 0
        for v in hdr + data:
            ck ^= v
        out["checksum"].append(f"Cksum: {ck:02X}")
    return out


async def scenario(b, rng):
    frames = make_frames(rng)
    prog = assemble_file(os.path.join(HERE, "maple_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, set_base=PIN_A, set_count=1,
                       out_base=PIN_B, out_count=1,
                       crc_out=True, crc_poly=0x0100, crc_init=0)
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_SET, (1 << PIN_A) | (1 << PIN_B))   # bus idles high
    await b.start(1)
    await b.run(50)
    bits = 0
    for hdr, data in frames:
        raw = hdr + data
        words = [(raw[i] << 8) | raw[i + 1] for i in range(0, len(raw), 2)]
        await b.send(0, words)
        bits += 8 * (len(raw) + 1) + 40
    await b.run(bits * 6 * (DIV + 1))           # let the FIFO drain and the end pattern finish
    return expected(frames)[ANNOTATION]
