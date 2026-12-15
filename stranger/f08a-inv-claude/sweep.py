"""Sweep: generate signals (gen.py) and play them into the hand-in
(stranger/kit/run_receive.py). Usage: python3 sweep.py FIRST_SEED COUNT [extra gen args] [-- --slow 220]"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
args = sys.argv[1:]
run_extra = []
if "--" in args:
    i = args.index("--")
    args, run_extra = args[:i], args[i + 1:]
first, count, gen_extra = int(args[0]), int(args[1]), args[2:]
bad = 0
for seed in range(first, first + count):
    out = os.path.join(TOP, ".tmp", "sweep")
    g = subprocess.run([sys.executable, os.path.join(HERE, "gen.py"), out, str(seed)] + gen_extra,
                       capture_output=True, text=True)
    r = subprocess.run([sys.executable, os.path.join(TOP, "stranger", "kit", "run_receive.py"), "f08a",
                        os.path.join(out, "SIGNAL.txt"), os.path.join(out, "MSGS.json")] + run_extra,
                       capture_output=True, text=True, cwd=TOP)
    lines = r.stdout.splitlines()
    summary = [ln for ln in lines if "messages right" in ln or ln.startswith("rules") or ln.startswith("host")]
    ok = r.returncode == 0 and not r.stderr.strip()
    if not ok:
        bad += 1
    print(("PASS " if ok else "FAIL ") + g.stdout.strip() + " | " + " | ".join(summary)
          + ("" if not r.stderr.strip() else " | STDERR: " + r.stderr.strip().replace("\n", " / ")))
print(f"{count - bad} of {count} clean")
