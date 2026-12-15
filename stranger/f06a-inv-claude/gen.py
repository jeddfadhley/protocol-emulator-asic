"""TALLY sender, written from TASK.md, for testing the receiver.

    python3 gen.py OUTDIR [--seed S] [--n N] [--rate R] [--jitter J] [--corner C]

Writes OUTDIR/signal.txt and OUTDIR/msgs.json for stranger/kit/run_receive.py.
Bit 16 = CLK (ui_in[0]), bit 17 = DAT (ui_in[1]).
"""
import argparse
import json
import os
import random


def check_byte(msg):
    c = 0x5A
    for b in msg:
        c = (((c << 1) | (c >> 7)) & 0xFF) ^ b
    return c


def symbols(msg):
    bits = []
    for b in list(msg) + [check_byte(msg)]:
        bits += [(b >> (7 - i)) & 1 for i in range(8)]
    while len(bits) % 3:
        bits.append(0)
    return [bits[i] * 4 + bits[i + 1] * 2 + bits[i + 2] for i in range(0, len(bits), 3)]


def bursts(msg):
    out = [(5, 1)]
    for v in symbols(msg):
        out.append(((v >> 1) + 1, v & 1))
    out.append((5, 0))
    return out


def build(groups, rng, rate=1.0, jitter=2, gap=None, hi=50, lo=50, bgap=200, dat_lead=100,
          lead=500, tail=2000):
    """groups: list of burst lists. Returns the change list [(clock, value)]."""
    J = lambda: rng.randint(-jitter, jitter) if jitter else 0
    edges = []          # (time, wire, level)
    t = float(lead)
    dat = 0
    for gi, bl in enumerate(groups):
        if gi:
            t += (gap if gap is not None else rng.randint(1000, 3000)) * rate
        for bi, (n, d) in enumerate(bl):
            if bi:
                t += bgap * rate
            if d != dat:
                edges.append((round(t - dat_lead * rate) + J(), 1, d))
                dat = d
            for p in range(n):
                if p:
                    t += lo * rate
                edges.append((round(t) + J(), 0, 1))
                t += hi * rate
                edges.append((round(t) + J(), 0, 0))
    if dat:
        edges.append((round(t + 100 * rate) + J(), 1, 0))
    t += tail
    edges.sort()
    changes = [(0, 0)]
    cur = 0
    for (tm, w, lv) in edges:
        cur = (cur & ~(1 << (16 + w))) | (lv << (16 + w))
        if changes[-1][0] == tm:
            changes[-1] = (tm, cur)
        else:
            assert tm > changes[-1][0]
            changes.append((tm, cur))
    changes.append((round(t), cur))
    return changes


def write(outdir, changes, msgs):
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, "signal.txt"), "w") as f:
        for c, v in changes:
            f.write(f"{c} {v:06x}\n")
    with open(os.path.join(outdir, "msgs.json"), "w") as f:
        json.dump([{"msg": m, "bits": 8 * len(m)} for m in msgs], f)


def random_msgs(rng, n):
    out = []
    for _ in range(n):
        L = rng.choice([1, 2, 15, rng.randint(1, 15)])
        out.append([rng.choice([0, 255, rng.randint(0, 255)]) for _ in range(L)])
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--n", type=int, default=12)
    ap.add_argument("--rate", type=float, default=None)
    ap.add_argument("--jitter", type=int, default=2)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    msgs = random_msgs(rng, a.n)
    rate = a.rate if a.rate is not None else rng.uniform(0.97, 1.03)
    write(a.outdir, build([bursts(m) for m in msgs], rng, rate, a.jitter), msgs)
    print(f"rate {rate:.4f}, {len(msgs)} messages")
