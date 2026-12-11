"""Setup/hold margins of the hand-in, in clocks (my check, not the judge):
for every SYNC/SDATA change, the clocks since the last falling BIT_CLK
edge (hold) and until the next one (setup), and where the change sits
relative to the BIT_CLK rise.

    python3 stranger/ac97/margins.py [--n N] [--phase P]
"""
import argparse
import asyncio
import collections
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_ac97 as C        # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--n", type=int, default=40)
ap.add_argument("--phase", type=float, default=0.3)
ap.add_argument("--seed", type=int, default=3)
a = ap.parse_args()
a.slow = 0
rng = random.Random(a.seed)
msgs = [C.rand_msg(rng) for _ in range(a.n)]
b, rec, problems, log = asyncio.run(C.run(a, msgs))
s = rec.samples
clk = [v & 1 for v in s]
falls = [n for n in range(1, len(s)) if clk[n - 1] and not clk[n]]
rises = [n for n in range(1, len(s)) if not clk[n - 1] and clk[n]]
hold, setup, after_rise = collections.Counter(), collections.Counter(), collections.Counter()
fi = ri = 0
for n in range(1, len(s)):
    if (s[n] ^ s[n - 1]) & (3 << 8):
        while fi < len(falls) and falls[fi] <= n:
            fi += 1
        while ri < len(rises) and rises[ri] <= n:
            ri += 1
        if fi and fi < len(falls):
            hold[n - falls[fi - 1]] += 1
            setup[falls[fi] - n] += 1
        if ri:
            after_rise[n - rises[ri - 1]] += 1
print("hold  (clocks after the previous fall):", dict(sorted(hold.items())))
print("setup (clocks before the next fall):  ", dict(sorted(setup.items())))
print("clocks after the latest rise:          ", dict(sorted(after_rise.items())))
