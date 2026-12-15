"""Where does the firmware split a frame? The TASK.md example frame
(tag 9, no data) at nominal timing, with one in-frame interval stretched
to G samples (and also one shortened, for the lower bound). Spec: G <= 150
keeps the frame (message received), G > 150 splits it (no message).
    python3 gapsweep.py G1 G2 ...
"""
import asyncio
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "kit"))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
import rxcommon                                  # noqa: E402
from pemu.bench import ModelBench               # noqa: E402

EX = [(0, 0), (50, 0), (100, 0), (150, 1), (200, 1), (250, 0), (300, 1), (350, 1), (400, 1),
      (450, 1), (500, 0), (550, 1), (600, 1), (650, 0), (700, 0), (750, 0), (800, 0), (850, 0),
      (900, 1), (950, 1), (1000, 1), (1050, 1), (1100, 1), (1150, 1)]


def samples_for(stretch_at, g):
    ts, t = [], 100
    for i, (_, w) in enumerate(EX):
        if i:
            t += g if i == stretch_at else 50
        ts.append((t, w))
    n = ts[-1][0] + 2000
    out, v, k = [], 0, 0
    for s in range(n):
        while k < len(ts) and ts[k][0] == s:
            v ^= 1 << (16 + ts[k][1])
            k += 1
        out.append(v)
    return out


A = rxcommon.load(os.path.join(HERE, "handin.py"), "handin")
for g in map(int, sys.argv[1:]):
    row = []
    for at in (1, 3, 5, 12, 23):        # inside a burst, at burst boundaries, in the end bursts
        b = ModelBench()
        got, rep = asyncio.run(rxcommon.run(b, samples_for(at, g), 0x30000, A, 1, 999, 999, 0))
        row.append("keep" if got == [{"tag": 9, "data": []}] else "split")
    print(g, row)
