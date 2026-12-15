"""Generate message sets, run the hand-in via run_tx.py, decode with decode.py.

    python3 stranger/f02b/check.py [SEEDS]     (from the repository root)
"""
import json
import os
import random
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
TMP = os.path.join(TOP, ".tmp")


def sets(seeds):
    yield "example", [[100, 4000]]
    yield "edges", [[0], [4095], [0] * 8, [4095] * 8, [0, 4095, 0, 4095, 0, 4095, 0, 4095],
                    [2618], [1, 2, 3], [4095, 0]]
    for s in range(seeds):
        rng = random.Random(s)
        msgs = []
        for _ in range(rng.randint(8, 16)):
            n = rng.randint(1, 8)
            msgs.append([rng.randint(0, 4095) for _ in range(n)])
        yield f"rand{s}", msgs


def main():
    seeds = int(sys.argv[1]) if len(sys.argv) > 1 else 6
    os.makedirs(TMP, exist_ok=True)
    bad = 0
    for name, msgs in sets(seeds):
        mj = os.path.join(TMP, f"m_{name}.json")
        tr = os.path.join(TMP, f"t_{name}.txt")
        json.dump([{"msg": m, "bits": 12 * len(m)} for m in msgs], open(mj, "w"))
        out = subprocess.run([sys.executable, os.path.join(TOP, "stranger/kit/run_tx.py"), "f02b", mj,
                              "--trace", tr], capture_output=True, text=True).stdout
        m = re.search(r"(\d+) clocks, \d+ pin changes; setup\(\) returned at clock (\d+)", out)
        end, start = int(m.group(1)), int(m.group(2))
        rule = "host rule: OK" in out
        dec = subprocess.run([sys.executable, os.path.join(HERE, "decode.py"), tr, str(start), str(end), mj],
                             capture_output=True, text=True).stdout
        ok = rule and "RESULT OK" in dec
        bad += not ok
        print(f"== {name}: {len(msgs)} msgs, clocks {end}, host rule {'OK' if rule else 'BROKEN'}, "
              f"{'PASS' if ok else 'FAIL'}")
        if not ok or name == "example":
            print(out)
            print(dec)
        else:
            print("  " + " | ".join(l for l in dec.splitlines() if l[:2] in ("T:", "W:", "of", "ga")))
    print("ALL PASS" if not bad else f"{bad} FAILED")


if __name__ == "__main__":
    main()
