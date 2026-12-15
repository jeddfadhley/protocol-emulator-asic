"""Stress signals at the receiver procedure's limits (TASK.md step 3-4),
beyond what a sender inside the tolerance would send: every cell's H/L
sits at an edge of its class window (exact integer limits), runs 40..999
samples, LOW runs up to 999 (one short of a GAP), GAPs of exactly 1000
LOW samples (the shortest the procedure accepts), HEADER 40 or 999.

python3 gen_edge.py OUTDIR SEED
"""
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen  # noqa: E402

COND = {
    0: lambda L, H: 15 * H >= 4 * L and 12 * H <= 5 * L,
    1: lambda L, H: 5 * H >= 3 * L and 16 * H <= 15 * L,
    2: lambda L, H: 15 * H >= 16 * L and 3 * H <= 5 * L,
    3: lambda L, H: 5 * H >= 12 * L and 4 * H <= 15 * L,
}


def edge_cell(rng, v):
    while True:
        L = rng.choice([40, 41, 999, 998, rng.randint(40, 999)])
        ok = [H for H in range(40, 1000) if COND[v](L, H)]
        if ok:
            return L, rng.choice([ok[0], ok[-1]])


def main():
    outdir, seed = sys.argv[1], int(sys.argv[2])
    rng = random.Random(seed)
    msgs = gen.messages(rng)
    s = [0] * rng.randint(1, 50)
    for m in msgs:
        s += [1] * rng.choice([40, 999, rng.randint(40, 999)])
        for b in m + [gen.check_byte(m)]:
            for v in gen.cells_of(b):
                L, H = edge_cell(rng, v)
                s += [0] * L + [1] * H
        s += [0] * rng.choice([1000, 1001, 1250])
    assert gen.decode(s) == msgs
    sp = os.path.join(outdir, f"edge_{seed}.txt")
    with open(sp, "w") as f:
        last = None
        for i, v in enumerate(s):
            if v != last:
                f.write(f"{i} {v << 16:x}\n")
                last = v
        f.write(f"{len(s)} 0\n")
    with open(os.path.join(outdir, f"edge_{seed}.json"), "w") as f:
        json.dump([{"msg": m, "bits": 8 * len(m)} for m in msgs], f)
    print(sp)


if __name__ == "__main__":
    main()
