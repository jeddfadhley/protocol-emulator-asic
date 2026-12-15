"""Invalid captures, to see the firmware's error status (expect a raise).

python3 gen_bad.py OUTDIR check|cells
  check: message 2 of 3 has a wrong CHECK byte
  cells: message 2 of 3 has two extra cells (count not a multiple of 4)
"""
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen  # noqa: E402


def main():
    outdir, kind = sys.argv[1], sys.argv[2]
    rng = random.Random(5)
    msgs = [[1, 2, 3], [200, 100], [7]]
    edges, t = [], 1000.0
    for i, m in enumerate(msgs):
        u = 100.0
        edges.append((t, 1)); t += 2 * u; edges.append((t, 0))
        chk = gen.check_byte(m) ^ (0x10 if kind == "check" and i == 1 else 0)
        cells = [v for b in m + [chk] for v in gen.cells_of(b)]
        if kind == "cells" and i == 1:
            cells += [1, 2]
        for v in cells:
            a, b = gen.TABLE[v]
            t += a * u; edges.append((t, 1))
            t += b * u; edges.append((t, 0))
        t += 2000
    s = gen.sample(edges, t, rng, 0)
    try:
        gen.decode(s)
        print("reference decoder: valid?!")
    except ValueError as e:
        print("reference decoder:", e)
    sp = os.path.join(outdir, f"bad_{kind}.txt")
    with open(sp, "w") as f:
        last = None
        for i, v in enumerate(s):
            if v != last:
                f.write(f"{i} {v << 16:x}\n")
                last = v
        f.write(f"{len(s)} 0\n")
    with open(os.path.join(outdir, f"bad_{kind}.json"), "w") as f:
        json.dump([{"msg": m, "bits": 8 * len(m)} for m in msgs], f)


if __name__ == "__main__":
    main()
