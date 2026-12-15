"""Random tests: python3 stranger/f11b/fuzz.py SEEDS
Each seed: 8-16 random messages (N 0..15, values 0..255, edge values often),
run through run_tx.py exactly as the judge would, then decoded by check.py."""
import json
import os
import random
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
TMP = os.path.join(TOP, ".tmp")


def main():
    seeds = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    bad = 0
    for seed in range(seeds):
        rng = random.Random(seed)
        msgs = []
        for _ in range(rng.randint(8, 16)):
            n = rng.choice([0, 15, rng.randint(0, 15)])
            pool = rng.choice([[0], [255], [0, 255], list(range(256))])
            msgs.append({"msg": {"data": [rng.choice(pool) for _ in range(n)]}, "bits": 8 * n})
        if seed == 0:   # every length once
            msgs = [{"msg": {"data": [(37 * n + k) & 255 for k in range(n)]}, "bits": 8 * n}
                    for n in range(16)]
        mp, tp = os.path.join(TMP, f"fz{seed}.json"), os.path.join(TMP, f"fz{seed}.txt")
        json.dump(msgs, open(mp, "w"))
        r = subprocess.run([sys.executable, os.path.join(TOP, "stranger/kit/run_tx.py"), "f11b", mp,
                            "--trace", tp], capture_output=True, text=True)
        start = int(re.search(r"returned at clock (\d+)", r.stdout).group(1))
        rule = "host rule: OK" in r.stdout
        c = subprocess.run([sys.executable, os.path.join(HERE, "check.py"), mp, tp, str(start), "--quiet"],
                           capture_output=True, text=True)
        clocks = re.search(r"(\d+) clocks", r.stdout).group(1)
        ok = rule and c.returncode == 0
        bad += not ok
        print(f"seed {seed}: {len(msgs)} msgs, {clocks} clocks, rule {'OK' if rule else 'BROKEN'}, "
              f"{(c.stdout + c.stderr).strip().splitlines()[-1]}")
    print("ALL OK" if not bad else f"{bad} FAILED")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
