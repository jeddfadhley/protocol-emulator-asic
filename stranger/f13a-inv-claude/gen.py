"""Test-signal generator for QUINTRUN (TASK.md), written from the spec only.

    python3 stranger/f13a/gen.py OUTDIR [--seed S] [--msgs K] [--rate R]
                                 [--jitter MODE] [--errors P] [--gap G]

Writes OUTDIR/SIGNAL.txt and OUTDIR/MSGS.json for stranger/kit/run_receive.py.
--rate      sender rate factor (0.97..1.03); default: random per seed
--jitter    rand (each edge +-2 samples, uniform), worst (every run as short
            as allowed, or as long as allowed: "short"/"long"), none
--errors P  probability per block of replacing one symbol by another (tests
            the GF(5) correction; the spec's receiver corrects it silently)
--gap G     inter-frame gap: 'min' (400 x rate) or 'rand' (400..5000)
--lens      message lengths: 'rand' (1..16), 'max' (all 16), 'zero' (16 zero bytes)
"""
import argparse
import json
import os
import random

NOM = [40, 70, 100, 130, 160]


def block(v):
    d = [v // 125, v // 25 % 5, v // 5 % 5, v % 5]
    c1 = -sum(d) % 5
    c2 = -(d[0] + 2 * d[1] + 3 * d[2] + 4 * d[3]) % 5
    return d + [c1, c2]


def decode_ref(r):
    """The spec's decoder, for checking the generator itself."""
    r = list(r)
    A = sum(r[:5]) % 5
    B = (r[0] + 2 * r[1] + 3 * r[2] + 4 * r[3] + r[5]) % 5
    inv = {1: 1, 2: 3, 3: 2, 4: 4}
    if A == 0 and B:
        r[5] = (r[5] - B) % 5
    elif A:
        w = B * inv[A] % 5
        k = 4 if w == 0 else w - 1
        r[k] = (r[k] - A) % 5
    return 125 * r[0] + 25 * r[1] + 5 * r[2] + r[3]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--msgs", type=int, default=0)
    ap.add_argument("--rate", type=float, default=None)
    ap.add_argument("--jitter", default="rand")
    ap.add_argument("--errors", type=float, default=0.0)
    ap.add_argument("--gap", default="rand")
    ap.add_argument("--lens", default="rand")
    a = ap.parse_args()
    rng = random.Random(a.seed)
    k = a.msgs or rng.randint(8, 16)
    rate = a.rate if a.rate is not None else rng.uniform(0.97, 1.03)
    msgs = []
    for _ in range(k):
        n = 16 if a.lens in ("max", "zero") else rng.randint(1, 16)
        style = rng.random() if a.lens != "zero" else 0.0
        if style < 0.15:
            m = [0] * n
        elif style < 0.3:
            m = [255] * n
        else:
            m = [rng.randint(0, 255) for _ in range(n)]
        msgs.append(m)

    # (level, nominal length) runs; START/symbols get edge jitter
    runs = [(1, rng.uniform(500, 3000))]
    for m in msgs:
        runs.append((0, 250))
        lvl = 1
        for v in [len(m)] + m:
            syms = block(v)
            assert decode_ref(syms) == v
            if rng.random() < a.errors:
                i = rng.randrange(6)
                bad = list(syms)
                bad[i] = (bad[i] + rng.randint(1, 4)) % 5
                assert decode_ref(bad) == v
                syms = bad
            for s in syms:
                runs.append((lvl, NOM[s]))
                lvl ^= 1
        assert lvl == 1
        gap = 400 if a.gap == "min" else rng.uniform(400, 5000)
        runs.append((1, gap))
    runs[-1] = (1, max(runs[-1][1], 1000) + 1000)

    # edges: rate-scaled nominal times, then +-2 samples per edge
    t, edges = 0.0, []
    for i, (lvl, d) in enumerate(runs[:-1]):
        t += d * rate
        edges.append(t)
    out, prev = [], 0
    for i, e in enumerate(edges):
        if a.jitter == "rand":
            j = rng.uniform(-2, 2)
        elif a.jitter in ("short", "long"):
            # alternate the edge shift so every run loses (or gains) ~4 samples
            j = (2 if i % 2 == 0 else -2) * (1 if a.jitter == "short" else -1)
        else:
            j = 0
        e = int(round(e + j))
        assert e > prev
        out.append(e)
        prev = e
    total = int(round(t + runs[-1][1] * rate))
    # check every run against the spec's windows (the sender's promise)
    bounds = [0] + out
    for (lvl, d), x0, x1 in zip(runs, bounds, bounds[1:] + [total]):
        n = x1 - x0
        if d == 250:
            assert 224 <= n <= 276, n
        elif d in NOM:
            s = NOM.index(d)
            assert 26 + 30 * s + 4 <= n <= 54 + 30 * s - 4 or a.jitter != "rand", (s, n)
            assert 26 + 30 * s <= n <= 54 + 30 * s, (s, n)
        else:
            assert n >= 300
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "SIGNAL.txt"), "w") as f:
        f.write(f"# rate {rate:.4f} jitter {a.jitter} errors {a.errors} seed {a.seed}\n")
        f.write("0 10000\n")
        lvl = 1
        for e in out:
            lvl ^= 1
            f.write(f"{e} {lvl << 16:x}\n")
        f.write(f"{total} 10000\n")
    with open(os.path.join(a.out, "MSGS.json"), "w") as f:
        json.dump([{"msg": m, "bits": 8 * len(m)} for m in msgs], f)
    print(f"{k} messages, rate {rate:.4f}, {total} clocks")


if __name__ == "__main__":
    main()
