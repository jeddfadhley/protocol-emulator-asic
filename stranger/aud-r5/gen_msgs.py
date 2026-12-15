"""Write a MSGS.json of branch addresses that exercises all four sizes.

    python3 stranger/aud/gen_msgs.py OUT.json [N] [SEED]
"""
import json
import random
import sys


def gen(n, seed):
    rng = random.Random(seed)
    out = [0xFFFF8A3C]
    fixed = [0xFFFF8A3C, 0xFFFF8A30, 0xFFFF8A00, 0xFFFF0000, 0x00000000, 0xFFFFFFFF,
             0x0000FFFF, 0xFFFF0000, 0x12345678, 0x12345679]
    out += fixed
    while len(out) < n:
        p = out[-1]
        k = rng.choice((4, 8, 16, 32, 0, 1))
        if k == 0:
            a = p
        elif k == 1:
            a = rng.choice((0, 0xFFFFFFFF, p ^ 0x80000000, p ^ 0x00010000, p ^ 0x8000))
        else:
            a = (p & ~((1 << k) - 1) & 0xFFFFFFFF) | rng.getrandbits(k)
        out.append(a)
    return out[:n]


if __name__ == "__main__":
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 200
    seed = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    json.dump([{"msg": a, "bits": 32} for a in gen(n, seed)], open(sys.argv[1], "w"))
