"""Test signal generator: J1850 VPW 1X frames as TASK.md describes them.

python3 gen.py OUTDIR SEED NMSG [mode]
mode: rand (every width uniform in its window) | fast | slow (all at the
window's low/high end) | mixA (active slow, passive fast) | mixB (the
opposite). IFS is always drawn in 300..600 us. Seed 0 puts TASK.md's example
first.
"""
import json
import os
import random
import sys

CLK = 50  # clocks per us


def crc8(bs):
    c = 0xFF
    for b in bs:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ 0x1D) & 0xFF if c & 0x80 else (c << 1) & 0xFF
    return c ^ 0xFF


assert crc8([0x68, 0x6A, 0xF1, 1, 0]) == 0x17
WIN = {"s": (49, 79), "l": (112, 145), "sof": (182, 218), "ifs": (300, 600)}


def width(rng, kind, active, mode):
    lo, hi = WIN[kind]
    if kind == "ifs":
        return rng.uniform(lo, hi)
    if mode == "fast":
        return lo
    if mode == "slow":
        return hi
    if mode == "mixA":
        return hi if active else lo
    if mode == "mixB":
        return lo if active else hi
    return rng.uniform(lo, hi)


def frame_syms(msg):
    bs = msg["header"] + msg["data"]
    bs = bs + [crc8(bs)]
    syms = [("sof", 1)]
    active = 0
    for b in bs:
        for i in range(7, -1, -1):
            bit = b >> i & 1
            long_ = bit ^ active          # passive: long = 1; active: long = 0
            syms.append(("l" if long_ else "s", active))
            active ^= 1
    return syms


def main():
    out, seed, n = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    mode = sys.argv[4] if len(sys.argv) > 4 else "rand"
    rng = random.Random(seed)
    msgs = []
    for _ in range(n):
        h0 = rng.randrange(8) << 5 | 1 << 3 | rng.randrange(8)
        msgs.append({"header": [h0, rng.randrange(256), rng.randrange(256)],
                     "data": [rng.randrange(256) for _ in range(rng.randint(1, 8))]})
    if seed == 0:
        msgs[0] = {"header": [104, 106, 241], "data": [1, 0]}
    t = rng.uniform(300, 600) * CLK + rng.random()
    changes = [(0, 0)]
    for m in msgs:
        for kind, lvl in frame_syms(m):
            changes.append((int(t), lvl << 16))
            t += width(rng, kind, lvl, mode) * CLK
        changes.append((int(t), 0))
        t += width(rng, "ifs", 0, mode) * CLK
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "sig.txt"), "w") as f:
        for c, v in changes:
            f.write(f"{c} {v:x}\n")
        f.write(f"{int(t)} 0\n")
    with open(os.path.join(out, "msgs.json"), "w") as f:
        json.dump([{"msg": m, "bits": 8 * (3 + len(m["data"]))} for m in msgs], f)


main()
