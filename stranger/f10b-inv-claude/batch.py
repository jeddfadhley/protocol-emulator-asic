"""Random and edge-case message sets through run_tx.py, each checked with check.py.
    python3 stranger/f10b/batch.py [runs] [seed]"""
import json
import os
import random
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
TMP = os.path.join(TOP, ".tmp")


def msgset(rng, k):
    if k == 0:   # extremes
        ms = [{"tag": 255, "data": [255] * 15}, {"tag": 0, "data": []}, {"tag": 255, "data": []},
              {"tag": 0, "data": [0] * 15}, {"tag": 5, "data": [200]}, {"tag": 250, "data": [251, 252, 253]},
              {"tag": 128, "data": list(range(240, 255))}, {"tag": 1, "data": [1]}]
    else:
        ms = []
        for _ in range(rng.randint(8, 16)):
            n = rng.choice([0, 15, rng.randint(0, 15)])
            ms.append({"tag": rng.randint(0, 255), "data": [rng.choice([0, 255, rng.randint(0, 255)]) for _ in range(n)]})
    return [{"msg": m, "bits": 8 + 8 * len(m["data"])} for m in ms]


def main():
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    rng = random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 1)
    bad = 0
    for k in range(runs):
        items = msgset(rng, k)
        mp, tp = os.path.join(TMP, f"b{k}.json"), os.path.join(TMP, f"b{k}.txt")
        json.dump(items, open(mp, "w"))
        r = subprocess.run([sys.executable, os.path.join(TOP, "stranger/kit/run_tx.py"), "f10b", mp,
                            "--trace", tp], capture_output=True, text=True)
        m = re.search(r"(\d+) clocks, .* setup\(\) returned at clock (\d+)", r.stdout)
        if r.returncode or not m:
            print(k, "RUN FAIL", r.stdout, r.stderr)
            bad += 1
            continue
        c = subprocess.run([sys.executable, os.path.join(HERE, "check.py"), mp, tp, m.group(2), m.group(1)],
                           capture_output=True, text=True)
        last = c.stdout.strip().splitlines()
        print(k, len(items), "msgs,", m.group(1), "clocks |", " | ".join(last[:2]), "|", last[-1])
        bad += c.returncode != 0
    print("failures:", bad)


if __name__ == "__main__":
    main()
