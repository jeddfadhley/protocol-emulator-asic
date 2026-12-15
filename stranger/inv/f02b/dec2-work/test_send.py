"""Sender + tests for f02b, written from SPEC.md."""
import random, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dec2 import decode, check_value


def digits_for(msg):
    h = len(msg) - 1
    out = [h]
    for w in list(msg) + [check_value(h, msg)]:
        out += [(w >> 9) & 7, (w >> 6) & 7, (w >> 3) & 7, w & 7]
    return out


def capture(msgs, rng, scale=None, jit=2, gap=4000, pre=1000, post=500, width=40, T=600):
    s = scale if scale is not None else rng.uniform(0.9, 1.1)
    stb_edges, dat = [], []
    base = pre
    for m in msgs:
        ds = digits_for(m)
        for j, k in enumerate(ds):
            e = base + T * j
            stb_edges.append(e * s)
            r = e + (k + 1) * T / 10
            dat.append(((r) * s, (r + width) * s))
        stb_edges.append((base + T * len(ds)) * s)
        base += T * len(ds) + gap
    n = int((base + post) * s) + 10
    stb = [0] * n
    J = lambda x: round(x + rng.uniform(-jit, jit))
    es = [J(e) for e in stb_edges]
    for a, b in zip(es[0::2], es[1::2]):
        for i in range(a, b):
            stb[i] = 1
    d = [0] * n
    for r, f in dat:
        for i in range(J(r), J(f)):
            d[i] = 1
    return [a | (b << 1) for a, b in zip(stb, d)]


assert check_value(1, [100, 4000]) == 2618
assert digits_for([100, 4000]) == [1, 0, 1, 4, 4, 7, 6, 4, 0, 5, 0, 7, 2]
rng = random.Random(7)
assert decode(capture([[100, 4000]], rng, scale=1, jit=0)) == ([[100, 4000]], [])
for w, ok in ((31, True), (49, True), (30, False), (50, False)):
    p = decode(capture([[5]], rng, scale=1, jit=0, width=w))[1]
    assert (not p) == ok, (w, p)
for g, ok in ((2000, True), (1999, False)):
    p = decode(capture([[1], [2]], rng, scale=1, jit=0, gap=g))[1]
    assert (not p) == ok, (g, p)
for T, ok in ((530, True), (670, True), (529, False), (671, False)):
    p = decode(capture([[1, 2]], rng, scale=1, jit=0, width=35, T=T))[1]
    assert (not p) == ok, (T, p)
bad = 0
for it in range(400):
    msgs = [[rng.randrange(4096) for _ in range(rng.randint(1, 8))] for _ in range(rng.randint(1, 4))]
    s = rng.choice([0.9, 1.1, rng.uniform(0.9, 1.1)])
    cap = capture(msgs, rng, scale=s, gap=rng.choice([2300, 4000, 20000]))
    m, p = decode(cap)
    if m != msgs or p:
        bad += 1; print("VALID FAIL", s, p[:3])
print("valid failures:", bad)
acc = 0
for it in range(600):
    msgs = [[rng.randrange(4096) for _ in range(rng.randint(1, 8))] for _ in range(rng.randint(1, 3))]
    cap = capture(msgs, rng)
    kind = it % 6
    if kind == 0:   # drop a DAT or STB pulse
        bit = rng.choice([1, 2])
        ones = [i for i in range(1, len(cap)) if cap[i] & bit and not cap[i - 1] & bit]
        i = rng.choice(ones)
        while cap[i] & bit:
            cap[i] &= ~bit; i += 1
    elif kind == 1:
        r = rng.randrange(len(cap) - 50)
        for i in range(r, r + 40):
            cap[i] |= 2
    elif kind == 2:
        cap = cap[:rng.randrange(len(cap) - 600)]
    elif kind == 3:
        f = rng.choice([0.85, 1.15, 0.8, 1.2])
        cap = [cap[int(i / f)] for i in range(int(len(cap) * f))]
    elif kind == 4:
        cap = [((c & 1) << 1) | ((c >> 1) & 1) for c in cap]
    else:
        ones = [i for i in range(1, len(cap)) if cap[i] != cap[i - 1]]
        r = rng.choice(ones)
        cap = cap[:r] + [cap[r]] * rng.randrange(10, 300) + cap[r:]
    m, p = decode(cap)
    if not p:
        acc += 1; print("accepted damage kind", kind, m == msgs)
print("damaged accepted:", acc)
