"""Extra test signals: minimal gaps and a few error captures.
    python3 edge_cases.py OUTDIR    (then run run_receive.py on each)"""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen  # noqa: E402

out = sys.argv[1]
rng = random.Random(99)
msgs = gen.random_msgs(rng, 16)
for c in ("fast", "slow", "random"):
    s = gen.stimulus(msgs, rng, c, lead=1, gap=250)
    assert gen.decode(s) == msgs
    gen.write(out, f"gap250_{c}", msgs, s)

# error captures: the hand-in should drop the bad message (NOTES.md)
good = [[1, 2], [3]]
def with_bad(tag, ls):
    s = gen.stimulus([good[0]], rng, "nominal", lead=10, gap=400)
    lv = s[-1]
    for n in ls:
        lv ^= 1
        s += [lv] * n
    lv ^= 1
    s += [lv] * 400
    s2 = gen.stimulus([good[1]], rng, "nominal", lead=1, gap=400)
    s += [v ^ (s2[0] ^ lv) for v in s2]      # continue at the same level
    gen.write(out, f"err_{tag}", good, s)

L = [5 * n for n in gen.lengths([0x5A])]
with_bad("ref", [55] + L[1:])                     # first symbol 11
with_bad("timing", L[:3] + [L[3] + 2] + L[4:])    # a spacing off by 2
with_bad("bits", L[:-1])                          # 7 bits
with_bad("lone", [])                              # one lone flip
with_bad("gap", L[:4] + [150] + L[4:])            # spacing 150 inside
