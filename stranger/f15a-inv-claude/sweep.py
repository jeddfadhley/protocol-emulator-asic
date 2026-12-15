"""Run gen.py + run_receive.py over many seeds and timing corners.
    python3 stranger/f15a/sweep.py [N]      (from the repository root)"""
import subprocess
import sys

N = int(sys.argv[1]) if len(sys.argv) > 1 else 10
cases = []
for s in range(N):
    cases.append((s, []))                                              # random rate, jitter 2
    cases.append((s, ["--rate", "0.97", "--gap", "800", "--tail", "400"]))
    cases.append((s, ["--rate", "1.03", "--gap", "800", "--tail", "400"]))
    cases.append((s, ["--rate", "0.97", "--jitter", "0"]))
    cases.append((s, ["--rate", "1.03", "--minlen", "15"]))
fails = 0
for i, (s, extra) in enumerate(cases):
    d = f".tmp/sw{i}"
    subprocess.run([sys.executable, "stranger/f15a/gen.py", d, "--seed", str(s)] + extra,
                   check=True, capture_output=True)
    slow = ["--slow", "220"] if i % 5 == 1 else []
    r = subprocess.run([sys.executable, "stranger/kit/run_receive.py", "f15a",
                        f"{d}/SIGNAL.txt", f"{d}/MSGS.json"] + slow, capture_output=True, text=True)
    ok = r.returncode == 0
    fails += not ok
    if not ok:
        print("FAIL", s, extra, slow, r.stdout[-600:], r.stderr[-600:])
print(f"{len(cases) - fails} of {len(cases)} passed")
