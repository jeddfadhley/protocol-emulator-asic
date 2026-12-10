"""Examiner's scratch check: measured timing of the generated signal."""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hidden as H  # noqa: E402


def check(sig):
    CLK, DATA, LOAD = 16, 17, 18
    ev = {k: [] for k in (CLK, DATA, LOAD)}
    for t in range(1, len(sig)):
        for k in ev:
            a, b = sig[t - 1] >> k & 1, sig[t] >> k & 1
            if a != b:
                ev[k].append((t, b))
    falls = [t for t, l in ev[CLK] if l == 0]
    rises = [t for t, l in ev[CLK] if l == 1]
    dch = [t for t, _ in ev[DATA]]
    lf = [t for t, l in ev[LOAD] if l == 0]
    lr = [t for t, l in ev[LOAD] if l == 1]
    return dict(
        hi=min(f - r for r, f in zip(rises, falls)),
        lo=min(r - f for f, r in zip(falls, rises[1:])),
        fall2fall=min(b - a for a, b in zip(falls, falls[1:])),
        rise2rise=min(b - a for a, b in zip(rises, rises[1:])),
        setup=min(min((f - d for d in dch if d <= f), default=999) for f in falls),
        hold=min(min((d - f for d in dch if d >= f), default=999) for f in falls),
        loadw=(min(r - f for f, r in zip(lf, lr)), max(r - f for f, r in zip(lf, lr))),
        clk2load=min(min(l - f for f in falls if f < l) for l in lf),
        load2clk=min(min(f - r for f in falls if f > r) for r in lr[:-1]),
        maxfall2fall=max(b - a for a, b in zip(falls, falls[1:])),
        nfalls=len(falls), length=len(sig))


for c in [None] + H.CORNERS:
    for s in range(3):
        m = H.messages(random.Random(s))
        print(c, check(H.stimulus(m, random.Random(s), c)))
