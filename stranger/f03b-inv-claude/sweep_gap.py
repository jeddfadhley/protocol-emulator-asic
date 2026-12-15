"""Sweep the GAP before a frame over more than one decoder sampling period
(1024 clocks) with the next START low at 372 and 428 (both must pass) and
at 371 and 429 (both must fail).  python3 stranger/f03b/sweep_gap.py A B STEP"""
import asyncio
import sys

import edge_test as E

a, b, step = (int(x) for x in sys.argv[1:4])
bad = 0
for G in range(a, b, step):
    for L, valid in ((371, False), (372, True), (428, True), (429, False)):
        runs = E.capture(E.frame(E.S1, gap=G), E.frame(E.S2, start=(L, 100)))
        got, probs = asyncio.run(E.play(runs, 2))
        ok = (got == [E.M1, E.M2]) == valid and not probs
        if not ok:
            bad += 1
            print("FAIL gap", G, "START low", L, got, probs, flush=True)
print("sweep", a, b, step, "failures:", bad)
