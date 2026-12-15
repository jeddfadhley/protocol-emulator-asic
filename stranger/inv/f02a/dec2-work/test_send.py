"""Sender + tests for f02a, written from SPEC.md."""
import random, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dec2 import decode, crc5, _k_of


def rises_for(msg):
    codes = list(msg) + [crc5(msg), 35]
    pos = []
    for c in codes:
        pos += [c // 6, c % 6]
    return [0] + [600 * (i + 1) + 100 * p for i, p in enumerate(pos)]


def capture(msgs, rng, scale=None, jit=2, gap=5000, pre=1000, post=500, width=40):
    s = scale if scale is not None else rng.uniform(0.97, 1.03)
    edges = []
    base = pre
    for m in msgs:
        rs = rises_for(m)
        for r in rs:
            edges.append(((base + r) * s, (base + r + width) * s))
        base += rs[-1] + gap
    n = int((base + post) * s) + 10
    samp = [0] * n
    for r, f in edges:
        r = round(r + rng.uniform(-jit, jit)); f = round(f + rng.uniform(-jit, jit))
        for i in range(r, f):
            samp[i] = 1
    return samp


assert crc5([7, 20]) == 15 and crc5([7]) == 23
assert rises_for([7, 20]) == [0, 700, 1300, 2100, 2600, 3200, 3900, 4700, 5300]
for k in range(1, 12):
    lo, hi = 100 * k - 4 * k - 6, 100 * k + 4 * k + 6
    assert _k_of(lo) == k and _k_of(hi) == k and _k_of(lo - 1) is None and _k_of(hi + 1) is None, k
rng = random.Random(5)
assert decode(capture([[7, 20]], rng, scale=1, jit=0)) == ([[7, 20]], [])
# width boundaries
for w, ok in ((33, True), (47, True), (32, False), (48, False)):
    p = decode(capture([[7, 20]], rng, scale=1, jit=0, width=w))[1]
    assert (not p) == ok, (w, p)
# gap boundaries (gap counted from END rising edge)
for g, ok in ((3000, True), (2999, False)):
    p = decode(capture([[1], [2]], rng, scale=1, jit=0, gap=g))[1]
    assert (not p) == ok, (g, p)
bad = 0
for it in range(400):
    msgs = [[rng.randrange(32) for _ in range(rng.randint(1, 25))] for _ in range(rng.randint(1, 4))]
    s = rng.choice([0.97, 1.03, rng.uniform(0.97, 1.03)])
    cap = capture(msgs, rng, scale=s, gap=rng.choice([3200, 5000, 20000]))
    m, p = decode(cap)
    if m != msgs or p:
        bad += 1; print("VALID FAIL", s, p[:3])
print("valid failures:", bad)
acc = 0
for it in range(500):
    msgs = [[rng.randrange(32) for _ in range(rng.randint(1, 25))] for _ in range(rng.randint(1, 3))]
    cap = capture(msgs, rng)
    kind = it % 5
    ones = [i for i in range(1, len(cap)) if cap[i] and not cap[i - 1]]
    if kind == 0:
        i = rng.choice(ones)
        while cap[i]:
            cap[i] = 0; i += 1
    elif kind == 1:
        r = rng.randrange(len(cap) - 50)
        for i in range(r, r + 40):
            cap[i] = 1
    elif kind == 2:
        cap = cap[:rng.randrange(len(cap) - 600)]
    elif kind == 3:
        f = rng.choice([0.9, 1.1, 1.06, 0.94])
        cap = [cap[int(i / f)] for i in range(int(len(cap) * f))]
    else:
        r = rng.choice(ones)
        cap = cap[:r] + [cap[r]] * rng.randrange(10, 300) + cap[r:]
    m, p = decode(cap)
    if not p:
        acc += 1; print("accepted damage kind", kind, m == msgs)
print("damaged accepted:", acc)
