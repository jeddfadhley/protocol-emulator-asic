"""Seesaw (f18b) sender, written from TASK.md, for testing the receiver.

    python3 gen.py OUTDIR [--seed S] [--n N] [--rate R] [--jitter J]
                          [--msgs JSON] [--corner fast|slow|nominal]

Writes OUTDIR/SIGNAL.txt and OUTDIR/MSGS.json for stranger/kit/run_receive.py.
Each message is drawn at random (1..10 values of 0..4095, with the edge
values 0, 4095 and lists of length 1 and 10 often) unless --msgs is given.
The timing: one rate factor for the whole capture (in [0.95, 1.05] unless
given), every edge moved by a random integer in [-J, J] samples (J = 2),
message gaps drawn in [1000, 3000] nominal samples.

The module also has `signal(...)`, used by tests.py to build captures with
exact run lengths and with errors.
"""
import argparse
import json
import os
import random

E, W = 1 << 16, 1 << 17


def digits(msg):
    ds = []
    for v in msg:
        ds += [v >> 9 & 7, v >> 6 & 7, v >> 3 & 7, v & 7]
    c = 0
    for d in ds:
        c = (c * 8 + d) % 61
    return ds + [c // 8, c % 8]


def pulses(msg):
    """[(wire, ...)] one entry per pulse: the wire bit."""
    out = []
    for k, d in enumerate(digits(msg)):
        out += [E if k % 2 == 0 else W] * (d + 1)
    return out


def runs_for(msgs, rng, rate=1.0, jitter=2, gaps=None, lead=None, tail=None):
    """Return a list of (value, length) runs. Nominal 40/40, gap >= 1000."""
    edges = []                      # (time, value after the edge) in float samples
    t = lead if lead is not None else rng.randint(1, 1500)
    for i, m in enumerate(msgs):
        for j, wire in enumerate(pulses(m)):
            if j:
                t += 40 * rate
            edges.append((t, wire))
            t += 40 * rate
            edges.append((t, 0))
        g = gaps[i] if gaps else rng.randint(1000, 3000)
        t += g * rate
    end = t + (tail if tail is not None else 0)
    # jitter every edge, keep the order
    out, prev = [], 0
    for (te, v) in edges:
        tj = round(te) + (rng.randint(-jitter, jitter) if jitter else 0)
        tj = max(tj, prev + 1)
        out.append((tj, v))
        prev = tj
    out.append((max(round(end), prev + 1), None))
    return out


def write_signal(path, edges):
    with open(path, "w") as f:
        f.write("0 0\n")
        for t, v in edges:
            f.write(f"{t} {0 if v is None else v:x}\n") if v is not None else f.write(f"{t} 0\n")


def random_msg(rng):
    n = rng.choice([1, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 10])
    pick = lambda: rng.choice([0, 4095, 7, 4088, 0o7777, rng.randrange(4096), rng.randrange(4096)])
    return [pick() for _ in range(n)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--n", type=int, default=12)
    ap.add_argument("--rate", type=float)
    ap.add_argument("--jitter", type=int, default=2)
    ap.add_argument("--msgs")
    ap.add_argument("--gap", type=int, help="every gap this many nominal samples")
    a = ap.parse_args()
    rng = random.Random(a.seed)
    msgs = json.loads(a.msgs) if a.msgs else [random_msg(rng) for _ in range(a.n)]
    rate = a.rate if a.rate is not None else rng.uniform(0.95, 1.05)
    gaps = [a.gap] * len(msgs) if a.gap else None
    edges = runs_for(msgs, rng, rate, a.jitter, gaps)
    os.makedirs(a.out, exist_ok=True)
    write_signal(os.path.join(a.out, "SIGNAL.txt"), edges)
    with open(os.path.join(a.out, "MSGS.json"), "w") as f:
        json.dump([{"msg": m, "bits": 12 * len(m)} for m in msgs], f)
    print(f"rate {rate:.4f}, {len(msgs)} messages, {edges[-1][0]} samples")


if __name__ == "__main__":
    main()
