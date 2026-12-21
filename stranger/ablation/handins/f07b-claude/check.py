"""Runs many signals through the kit's runner (with the ablation check):
    python3 stranger/f07b/check.py FIRST-LAST [MODE ...]      from the top folder"""
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
sys.path.insert(0, HERE)
import gen_signal  # noqa: E402

MODES = "rand fast slow short zeros ff limit30 limit150 err".split()
KIT = os.path.join(TOP, "stranger", "kit")


def one(job):
    seed, mode, slow = job
    base = os.path.join(TOP, ".tmp", f"{mode}{seed}_{slow}")
    k = gen_signal.write(base, seed, mode)
    p = subprocess.run([sys.executable, os.path.join(KIT, "ablation_check.py"), os.path.join(KIT, "run_receive.py"),
                        "f07b", base + ".txt", base + ".json", "--slow", str(slow)], capture_output=True, text=True)
    good = p.returncode == 0 and "ABLATION RULE: OK" in p.stdout and "rules: OK" in p.stdout
    reads = [ln for ln in p.stdout.splitlines() if ln.startswith("host reads")]
    return good, job, k, reads, p.stdout + p.stderr


if __name__ == "__main__":
    lo, hi = map(int, sys.argv[1].split("-"))
    jobs = [(s, m, slow) for s in range(lo, hi + 1) for m in (sys.argv[2:] or MODES) for slow in (0, 204, 220)]
    bad = 0
    with ThreadPoolExecutor(int(os.environ.get("JOBS", 8))) as ex:
        for good, job, k, reads, text in ex.map(one, jobs):
            print("ok  " if good else "FAIL", job, k, *reads)
            if not good:
                bad += 1
                print(text)
    print(f"{len(jobs) - bad} of {len(jobs)} pass")
