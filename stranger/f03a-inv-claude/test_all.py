"""Batch checks of the hand-in through stranger/kit/run_receive.py.

    python3 stranger/f03a/test_all.py random N      N random captures (+ corners)
    python3 stranger/f03a/test_all.py bounds        window boundaries, one run at a time
"""
import json
import os
import subprocess
import sys

TOP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
TMP = os.path.join(TOP, ".tmp")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sig  # noqa: E402


def run(d, slow=0):
    cmd = [sys.executable, os.path.join(TOP, "stranger/kit/run_receive.py"), "f03a",
           os.path.join(d, "SIGNAL.txt"), os.path.join(d, "MSGS.json")]
    if slow:
        cmd += ["--slow", str(slow)]
    p = subprocess.run(cmd, capture_output=True, text=True, cwd=TOP)
    ret = None
    for ln in p.stdout.splitlines():
        if ln.startswith("returned:"):
            ret = json.loads(ln[9:])
    return p.returncode == 0, ret, p.stdout


def random_tests(n):
    bad = 0
    cases = []
    for s in range(n):
        cases.append((s, []))
    for s, r in [(1000, 0.97), (1001, 1.03), (1002, 0.97), (1003, 1.03)]:
        cases.append((s, ["--rate", str(r)]))
    for s in (2000, 2001):
        cases.append((s, ["--mingap", "--rate", "0.97"]))
    for s in (3000, 3001):
        cases.append((s, ["--mingap", "--rate", "1.03"]))
    for s, extra in cases:
        d = os.path.join(TMP, f"r{s}")
        subprocess.run([sys.executable, os.path.join(TOP, "stranger/f03a/sig.py"), d, str(s)] + extra,
                       capture_output=True, cwd=TOP, check=True)
        slow = 220 if s % 5 == 0 else 0
        ok, ret, out = run(d, slow)
        print(f"seed {s} {' '.join(extra)} slow={slow}: {'PASS' if ok else 'FAIL'}")
        if not ok:
            bad += 1
            print(out)
    print(f"{bad} failures of {len(cases)}")


def bounds():
    msg = [165]
    base = sig.frame_runs(msg)          # START, then 12 trits
    # (index in base, length, expect ok)
    checks = []
    for lo, hi in [(42, 58), (70, 90), (98, 122)]:
        for i in (1, 2):                 # a low run (t1) and a high run (t2)
            t = {50: 0, 80: 1, 110: 2}[base[i]]
            # replace this run by the window of its own trit
            w = [(42, 58), (70, 90), (98, 122)][t]
            if (lo, hi) != w:
                continue
            checks += [(i, lo, True), (i, hi, True), (i, lo - 1, False), (i, hi + 1, False)]
    # trit 0 on a low run (index 3) and a high run (index 12: last, trit 0)
    checks += [(3, 42, True), (3, 58, True), (3, 41, False), (3, 59, False)]
    checks += [(12, 42, True), (12, 58, True), (12, 41, False), (12, 59, False)]
    # trit 1 low (index 1), trit 1 high (4), trit 2 high (2), trit 2 low (7: t7=2)
    checks += [(4, 70, True), (4, 90, True), (4, 69, False), (4, 91, False)]
    checks += [(7, 98, True), (7, 122, True), (7, 97, False), (7, 123, False)]
    checks += [(0, 180, True), (0, 220, True), (0, 179, False), (0, 221, False)]
    bad = 0
    for i, n, expect in checks:
        runs = list(base)
        runs[i] = n
        for gap, gexp in [(1000, True)]:
            d = os.path.join(TMP, "b")
            sig.write(d, *sig.render([300] + runs + [gap], 1.0, 0, None), [msg])
            ok, ret, out = run(d)
            good = (ret == [msg]) == expect
            bad += not good
            print(f"run {i} = {n}: returned {ret}, expected {'ok' if expect else 'error'}: "
                  f"{'good' if good else 'WRONG'}")
    # frame end: final low run 400 accepted, 399 (then high) is an error
    for gap, expect in [(400, True), (399, False), (123, False)]:
        d = os.path.join(TMP, "b")
        runs = list(base) + [gap] + list(base) + [1000]
        sig.write(d, *sig.render([300] + runs, 1.0, 0, None), [msg, msg])
        ok, ret, out = run(d)
        good = (ret == [msg, msg]) == expect
        bad += not good
        print(f"gap {gap}: returned {ret}: {'good' if good else 'WRONG'}")
    print(f"{bad} wrong of {len(checks) + 3}")


if __name__ == "__main__":
    if sys.argv[1] == "random":
        random_tests(int(sys.argv[2]))
    else:
        bounds()
