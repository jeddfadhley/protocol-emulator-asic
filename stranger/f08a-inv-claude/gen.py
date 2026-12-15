"""OTQ-4 test signals, written from TASK.md, plus a reference decoder that
follows the spec's receiver algorithm (to check the generated signal).

    python3 gen.py OUTDIR SEED [--rate R] [--jitter J] [--gap lo,hi]
                   [--lead N] [--n K] [--words lo,hi] [--corrupt KIND]

Writes OUTDIR/SIGNAL.txt and OUTDIR/MSGS.json for stranger/kit/run_receive.py.
"""
import argparse
import json
import os
import random


def check_digits(digits):
    c = 0
    for v in digits:
        c = (c * 11 + v + 1) % 509
    return [c // 64, (c // 8) % 8, c % 8]


def masks_of(msg):
    digits = []
    for w in msg:
        digits += [w >> 9 & 7, w >> 6 & 7, w >> 3 & 7, w & 7]
    digits += check_digits(digits)
    masks = []
    for v in digits:
        par = (v & 1) + (v >> 1 & 1) + (v >> 2 & 1)
        masks.append(v | (8 if par % 2 == 0 else 0))
    close = 0
    for m in masks:
        close ^= m
    masks.append(close)
    return masks


def build(msgs, rng, rate=None, jitter=2, gap=(300, 800), lead=None, tail=None, corrupt=None):
    """Edge times per wire -> list of samples (bit k = wire k)."""
    r = rate if rate is not None else rng.uniform(0.95, 1.05)
    edges = []                      # (time, wire)
    t = lead if lead is not None else rng.randint(0, 600)
    t = float(t)
    for mi, msg in enumerate(msgs):
        ms = masks_of(msg)
        if corrupt == "parity" and mi == len(msgs) // 2:
            ms[1] ^= 8              # P alone: an even mask
            ms[-1] ^= 8
        if corrupt == "check" and mi == len(msgs) // 2:
            ms[0] ^= 1 | 8          # digit changes, parity kept, closing fixed below
            ms[-1] ^= 1 | 8
        for i, m in enumerate(ms):
            base = t + i * 50 * r
            if corrupt == "timing" and mi == len(msgs) // 2 and i == 3:
                base += 15
            wires = [k for k in range(4) if m >> k & 1]
            for wi, k in enumerate(wires):
                if build.alt:   # worst case: events alternately late/early, 4 samples of skew
                    s = 1 if i % 2 == 0 else -1
                    j = s * jitter if wi == 0 else (-s * jitter if wi == 1 else s * jitter)
                    edges.append((base + j, k))
                else:
                    edges.append((base + rng.uniform(-jitter, jitter), k))
        t = t + (len(ms) - 1) * 50 * r + rng.uniform(*gap) * r
    last = max(e[0] for e in edges) if edges else 0
    end = int(last) + 1 + (tail if tail is not None else int(rng.uniform(260, 900)))
    n = end
    flips = [[] for _ in range(4)]
    for tt, k in edges:
        flips[k].append(max(1, int(round(tt))))
    samples = [0] * n
    for k in range(4):
        for s in sorted(flips[k]):
            for i in range(s, n):
                samples[i] ^= 1 << k
    return samples, r


def decode(samples):
    """The spec's receiver algorithm. Returns (messages, errors)."""
    errs = []
    if samples[0] & 15:
        errs.append("first sample")
    edges = []
    for i in range(1, len(samples)):
        d = (samples[i] ^ samples[i - 1]) & 15
        for k in range(4):
            if d >> k & 1:
                edges.append((i, k))
    events = []
    j = 0
    while j < len(edges):
        t = edges[j][0]
        mask, last = 0, t
        while j < len(edges) and edges[j][0] <= t + 12:
            if mask >> edges[j][1] & 1:
                errs.append(f"double edge at {t}")
            mask |= 1 << edges[j][1]
            last = edges[j][0]
            j += 1
        events.append((t, mask, last))
    groups, cur = [], []
    for i, ev in enumerate(events):
        if cur:
            d = ev[0] - cur[-1][0]
            if 42 <= d <= 58:
                cur.append(ev)
                continue
            if d < 250:
                errs.append(f"timing d={d} at {ev[0]}")
            groups.append(cur)
        cur = [ev]
    if cur:
        groups.append(cur)
    msgs = []
    for g in groups:
        for t, m, _ in g:
            if bin(m).count("1") % 2 == 0:
                errs.append(f"even mask at {t}")
        n = len(g)
        if n < 8 or n > 44 or n % 4:
            errs.append(f"count {n}")
            continue
        if samples[g[-1][2]] & 15:
            errs.append("not zero after")
        digits = [m & 7 for _, m, _ in g[:-1]]
        data, k = digits[:-3], digits[-3:]
        c = 0
        for v in data:
            c = (c * 11 + v + 1) % 509
        if c != 64 * k[0] + 8 * k[1] + k[2]:
            errs.append(f"check at {g[0][0]}")
        msgs.append([512 * data[i] + 64 * data[i + 1] + 8 * data[i + 2] + data[i + 3]
                     for i in range(0, len(data), 4)])
    if events and len(samples) - events[-1][0] < 250:
        errs.append("cut off")
    return msgs, errs


def random_msgs(rng, n, words=(1, 10)):
    out = []
    for _ in range(n):
        w = rng.randint(*words)
        kind = rng.random()
        if kind < 0.1:
            out.append([0] * w)
        elif kind < 0.2:
            out.append([4095] * w)
        else:
            out.append([rng.randint(0, 4095) for _ in range(w)])
    return out


build.alt = False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("seed", type=int)
    ap.add_argument("--rate", type=float)
    ap.add_argument("--jitter", type=float, default=2.0)
    ap.add_argument("--gap", default="300,800")
    ap.add_argument("--lead", type=int)
    ap.add_argument("--tail", type=int)
    ap.add_argument("--n", type=int)
    ap.add_argument("--words", default="1,10")
    ap.add_argument("--corrupt")
    ap.add_argument("--alt", action="store_true")
    a = ap.parse_args()
    build.alt = a.alt
    rng = random.Random(a.seed)
    n = a.n if a.n is not None else rng.randint(8, 16)
    msgs = random_msgs(rng, n, tuple(int(x) for x in a.words.split(",")))
    gap = tuple(float(x) for x in a.gap.split(","))
    samples, r = build(msgs, rng, a.rate, a.jitter, gap, a.lead, a.tail, a.corrupt)
    got, errs = decode(samples)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "SIGNAL.txt"), "w") as f:
        prev = None
        for i, v in enumerate(samples):
            if v != prev:
                f.write(f"{i} {v << 16:06x}\n")
                prev = v
        f.write(f"{len(samples)} {samples[-1] << 16:06x}\n")
    with open(os.path.join(a.out, "MSGS.json"), "w") as f:
        json.dump([{"msg": m, "bits": 12 * len(m)} for m in msgs], f)
    ok = got == msgs and not errs
    print(f"seed {a.seed}: {n} msgs, rate {r:.4f}, {len(samples)} samples; reference decoder: "
          + ("OK" if ok else f"errors {errs[:4]} match={got == msgs}"))


if __name__ == "__main__":
    main()
