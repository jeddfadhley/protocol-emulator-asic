"""Check a run_handin.py --trace file (no card attached there, so no responses):
python3 stranger/sdcard_sd/check_trace.py TRACE MSGS.json"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_sd as c  # noqa: E402

ch = [(int(a), int(b, 16)) for a, b in (l.split() for l in open(sys.argv[1]))]
msgs = [it["msg"] for it in json.load(open(sys.argv[2]))]
c.answers = lambda cmd, arg: 0          # no card on the runner
s, j, v = [], 0, ch[0][1]
for k in range(ch[-1][0] + 1000):
    while j < len(ch) and ch[j][0] <= k:
        v = ch[j][1]
        j += 1
    s.append(v)
errs, nc = c.check(s, msgs)
print(errs or "OK", nc, "CLK cycles")
