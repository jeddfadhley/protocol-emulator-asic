"""Sanity test of check.py: it must reject corrupted recordings."""
import asyncio
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check as C                              # noqa: E402

msgs = C.gen(random.Random(5), 6)
A = C.r5common.load(os.path.join(HERE, "handin.py"), "handin")
b = C.ModelBench()
b.gpio(C.Peripheral(lambda k, a: a & 0xFF))
rec = b.monitor(C.Rec())
asyncio.run(C.r5common.run(b, C.H(msgs), A, msgs))
s = rec.samples
print("clean:", C.check(s, msgs)[0] or "OK")
rises = [i for i in range(1, len(s)) if s[i] >> 9 & 1 and not s[i - 1] >> 9 & 1]


def mut(name, f):
    t = list(s)
    f(t)
    p = C.check(t, msgs)[0]
    print(f"{name}: {'caught: ' + p[0] if p else 'NOT CAUGHT'}")


r = rises[5]          # an address clock of the first cycle
mut("flip an address bit", lambda t: [t.__setitem__(i, t[i] ^ 1) for i in range(r - 1, r + 3)])
mut("long high phase", lambda t: t.__setitem__(r + 2, t[r + 2] | 1 << 9))
mut("LAD change while high", lambda t: [t.__setitem__(i, t[i] ^ 2) for i in range(r, r + 4)])
r1 = rises[1]
mut("LFRAME# rises with LCLK", lambda t: t.__setitem__(r1, t[r1] | 1 << 8))
mut("LFRAME# low mid-cycle", lambda t: [t.__setitem__(i, t[i] & ~(1 << 8)) for i in range(r + 1, r + 5)])
