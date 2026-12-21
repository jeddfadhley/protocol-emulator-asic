"""Runs gen.py signals through the kit's checker (from the top directory:
python3 stranger/f13b/sweep.py). Good signals must be received exactly with
all rules OK; bad ones must be reported."""
import itertools
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

ones, full = ",".join(["1"] * 16), ",".join(["16"] * 16)
cases = []
for rate, jit, slow in itertools.product((.97, 1.0, 1.03), ("ext", "0"), (0, 220)):
    for lens in (ones, full, "1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16"):
        cases.append((f"--rate {rate} --jit {jit} --gap 300 --lens {lens} --flips .5", slow, True))
for i in range(60):
    cases.append((f"--flips {(0, .2, 1)[i % 3]}", (0, 220)[i % 2], True))
cases.append((f"--gap 12000 --lens {ones}", 220, True))
for bad in ("uncorr", "hdr", "short", "long", "d30", "d36", "d64", "d100", "d148"):
    for _ in range(4):
        cases.append((f"--bad {bad} --lens 3,7,2,1,4", 220, False))


def one(k):
    args, slow, good = cases[k]
    out = f".tmp/s{k}"
    subprocess.run([sys.executable, "stranger/f13b/gen.py", out, str(k)] + args.split(), check=True)
    p = subprocess.run([sys.executable, "stranger/kit/pio_check.py", "stranger/kit/run_receive.py", "f13b",
                        out + ".txt", out + ".json", "--slow", str(slow)], capture_output=True, text=True)
    t = p.stdout
    if good:
        ok = p.returncode == 0 and "\nrules: OK" in t and "PLAIN-PIO RULE: OK" in t
    else:
        want = "uncorrectable" if "uncorr" in args else "spacing" if "--bad d" in args else "length"
        ok = "hand-in raised ValueError" in t and want in t
    return ok, k, args, slow, [ln for ln in t.splitlines() if ln.startswith(("host", "rules"))]


with ThreadPoolExecutor(os.cpu_count()) as ex:         # longest signals first
    order = sorted(range(len(cases)), key=lambda k: -len(cases[k][0]))
    res = sorted(ex.map(one, order), key=lambda r: r[1])
for r in res:
    if not r[0] or "-v" in sys.argv:
        print("ok  " if r[0] else "FAIL", *r[1:])
for good in (True, False):
    sel = [r for r in res if cases[r[1]][2] == good]
    print("good signals received:" if good else "bad signals reported:", sum(r[0] for r in sel), "of", len(sel))
