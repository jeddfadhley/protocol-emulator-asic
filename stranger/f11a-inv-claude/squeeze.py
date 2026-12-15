"""Extreme-timing test: every run of every message at the shortest (S = 600)
or longest (S = 2700) length the spec's windows accept, gaps of exactly
1000, so the firmware's per-run time and the 16-bit arithmetic are pushed
to their limits.   python3 stranger/f11a/squeeze.py {short|long} [SEED]
"""
import json
import os
import random
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
sys.path.insert(0, HERE)
import gen  # noqa: E402


def main():
    mode = sys.argv[1]
    rng = random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 1)
    msgs = [[0] * 16, [255] * 16, [0], [rng.randint(0, 255) for _ in range(16)],
            [rng.randint(0, 255) for _ in range(rng.randint(1, 16))]]
    edges, t = [], 50
    for m in msgs:
        units = gen.runs_units(m)
        if mode == "short":
            S = 600
            stair = [300, 150, 75, 75]
            ln = {k: -(-(4 * k - 1) * S // 64) for k in range(2, 7)}
        else:
            S = 2700
            stair = [1350, 675, 337, 338]
            ln = {k: (4 * k + 1) * S // 64 for k in range(2, 7)}
        runs = stair + [ln[k] for k in units[4:]]
        es = [t]
        for r in runs:
            es.append(es[-1] + r)
        edges += es
        t = es[-1] + 1000
    end = edges[-1] + 1
    gen.write(os.path.join(TOP, ".tmp", "sq"), msgs, edges, end)
    out = subprocess.run([sys.executable, os.path.join(TOP, "stranger/kit/run_receive.py"), "f11a",
                          os.path.join(TOP, ".tmp/sq/SIGNAL.txt"), os.path.join(TOP, ".tmp/sq/MSGS.json")],
                         capture_output=True, text=True).stdout
    print(out)


if __name__ == "__main__":
    main()
