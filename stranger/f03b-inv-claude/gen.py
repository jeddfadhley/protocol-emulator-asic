"""TESSERA sender for testing (written from TASK.md), plus a decoder of the
spec's error rules to check the generated signals.

    python3 gen.py OUTDIR [--seed S] [--n N] [--rate R] [--jitter J]
                   [--gap G] [--corner fast|slow|random]

writes OUTDIR/sig.txt and OUTDIR/msgs.json for stranger/kit/run_receive.py.
Runs are produced by placing every edge at its nominal time x rate plus a
uniform jitter of +-J samples, rounded to a sample.
"""
import argparse
import json
import os
import random

WINDOWS = [(33, 47), (72, 88), (111, 129), (150, 170)]
LOW = [40, 80, 120, 160]


def symbols(msg):
    c, vals = msg["ch"], msg["vals"]
    s = [c >> 2, c & 3]
    for v in vals:
        s += [(v >> (2 * (5 - j))) & 3 for j in range(6)]
    k = sum((2 * i + 1) * d for i, d in enumerate(s)) % 16
    return s + [k >> 2, k & 3]


def nominal_runs(msgs, rng, gap_fn, lead):
    """[(level, nominal length)] including idle lead and tail."""
    runs = [(1, lead)]
    for m in msgs:
        runs += [(0, 400), (1, 100)]
        syms = symbols(m)
        for j, d in enumerate(syms):
            runs.append((0, LOW[d]))
            runs.append((1, 200 - LOW[d] if j < len(syms) - 1 else gap_fn(rng)))
    return runs


def render(runs, rate, jitter, rng, ui_bit=16):
    """Edge times = cumulative nominal * rate + jitter; returns change list."""
    t = 0.0
    edges = []
    for lvl, n in runs:
        edges.append((t, lvl))
        t += n
    end = t * rate
    out, last = [], -1
    for i, (tn, lvl) in enumerate(edges):
        e = 0 if i == 0 else round(tn * rate + rng.uniform(-jitter, jitter))
        if e <= last:
            raise ValueError("edges collide")
        out.append((e, (1 << ui_bit) if lvl else 0))
        last = e
    out.append((round(end), None))
    return out


def decode(levels):
    """The spec's 'Errors' procedure over a list of (level, length) runs."""
    runs = levels
    msgs = []
    if not runs:
        return msgs
    if runs[0][0] == 0:
        raise ValueError("first run low")
    i = 1
    while True:
        if i >= len(runs):
            return msgs
        lvl, n = runs[i]
        if i == len(runs) - 1 or not 372 <= n <= 428:
            raise ValueError(f"START low {n} at run {i}")
        i += 1
        n = runs[i][1]
        if i == len(runs) - 1 or not 88 <= n <= 112:
            raise ValueError(f"START high {n} at run {i}")
        i += 1
        syms = []
        while True:
            if i >= len(runs) or i == len(runs) - 1:
                raise ValueError("cut off")
            L = runs[i][1]
            d = [a <= L <= b for a, b in WINDOWS]
            if not any(d):
                raise ValueError(f"symbol low {L} at run {i}")
            syms.append(d.index(True))
            H = runs[i + 1][1]
            if H >= 600:
                i += 2
                break
            if not 186 <= L + H <= 214:
                raise ValueError(f"period {L + H} at run {i}")
            if i + 2 >= len(runs):
                raise ValueError("cut off")
            i += 2
        n = len(syms)
        if (n - 4) % 6 or not 1 <= (n - 4) // 6 <= 9:
            raise ValueError(f"{n} symbols")
        k = sum((2 * j + 1) * d for j, d in enumerate(syms[:-2])) % 16
        if syms[-2:] != [k >> 2, k & 3]:
            raise ValueError("check")
        ch = syms[0] * 4 + syms[1]
        vals = []
        for v in range((n - 4) // 6):
            x = 0
            for d in syms[2 + 6 * v: 8 + 6 * v]:
                x = x * 4 + d
            vals.append(x)
        msgs.append({"ch": ch, "vals": vals})


def to_runs(changes):
    runs = []
    for (t0, v), (t1, _) in zip(changes, changes[1:]):
        runs.append((1 if v else 0, t1 - t0))
    return runs


def random_msgs(rng, n):
    out = []
    for _ in range(n):
        k = rng.randint(1, 9)
        out.append({"ch": rng.randint(0, 15), "vals": [rng.randint(0, 4095) for _ in range(k)]})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--n", type=int, default=0, help="messages (0: random 8..16)")
    ap.add_argument("--rate", type=float, default=None)
    ap.add_argument("--jitter", type=float, default=2.0)
    ap.add_argument("--gap", type=int, default=None, help="fixed nominal GAP")
    ap.add_argument("--msgs", help="JSON list of messages to send instead of random ones")
    ap.add_argument("--extreme", action="store_true", help="jitter always +-J (sign random)")
    a = ap.parse_args()
    rng = random.Random(a.seed)
    msgs = json.loads(a.msgs) if a.msgs else random_msgs(rng, a.n or rng.randint(8, 16))
    rate = a.rate if a.rate is not None else rng.uniform(0.97, 1.03)
    # GAP: sender minimum 800 nominal (x rate), else random up to 3000
    gap_fn = (lambda r: a.gap) if a.gap else (lambda r: r.randint(800, 3000))
    runs = nominal_runs(msgs, rng, gap_fn, lead=rng.randint(1, 3000))
    runs[-1] = (1, max(runs[-1][1], 800))
    if a.extreme:
        class R(random.Random):
            def uniform(self, lo, hi):
                return hi if self.random() < 0.5 else lo
        jr = R(a.seed + 7)
    else:
        jr = rng
    ch = render(runs, rate, a.jitter, jr)
    got = decode(to_runs(ch))
    assert got == msgs, (got, msgs)
    os.makedirs(a.outdir, exist_ok=True)
    with open(os.path.join(a.outdir, "sig.txt"), "w") as f:
        for t, v in ch[:-1]:
            f.write(f"{t} {v:x}\n")
        f.write(f"{ch[-1][0]} {ch[-2][1]:x}\n")
    with open(os.path.join(a.outdir, "msgs.json"), "w") as f:
        json.dump([{"msg": m, "bits": 4 + 12 * len(m["vals"])} for m in msgs], f)
    print(f"{len(msgs)} messages, rate {rate:.4f}, {ch[-1][0]} clocks")


if __name__ == "__main__":
    main()
