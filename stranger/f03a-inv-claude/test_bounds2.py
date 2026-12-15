"""Every run of a frame holding all eight 3-bit groups, at both edges of its
window (must decode) and one sample outside (must be an error)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sig  # noqa: E402
from test_all import TMP, run  # noqa: E402

WIN = {50: (42, 58), 80: (70, 90), 110: (98, 122), 200: (180, 220)}
msg = [0x05, 0x39, 0x77]          # groups 000 001 010 011 100 101 110 111 ...
base = sig.frame_runs(msg)
bad = n = 0
for i, r in enumerate(base):
    lo, hi = WIN[r]
    for v, expect in [(lo, True), (hi, True), (lo - 1, False), (hi + 1, False)]:
        runs = list(base)
        runs[i] = v
        d = os.path.join(TMP, "b2")
        sig.write(d, *sig.render([300] + runs + [400] + base + [600], 1.0, 0, None), [msg, msg])
        ok, ret, out = run(d)
        good = (ret == [msg, msg]) == expect
        n += 1
        bad += not good
        if not good:
            print(f"run {i} ({'high' if i % 2 == 0 else 'low'}) = {v}: returned {ret}  WRONG")
print(f"{bad} wrong of {n}")
