"""QUARUN sender (test tool, written from TASK.md only).

    python3 stranger/f04a/gen_signal.py OUTDIR [--seed N] [--count K]
            [--rate R] [--jitter J] [--msgs JSON]

Writes OUTDIR/SIGNAL.txt and OUTDIR/MSGS.json for stranger/kit/run_receive.py.
--rate R: fixed rate factor (e.g. 1.03); default random in [0.97, 1.03].
--jitter J: max edge jitter in samples (default 2), uniform per edge.
"""
import argparse
import json
import os
import random

U = 50


def crc8(data):
    c = 0
    for b in data:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ 0x2F) & 0xFF if c & 0x80 else (c << 1) & 0xFF
    return c


def frame_units(msg):
    """Runs of one frame, in units, first run high."""
    body = list(msg) + [crc8(msg)]
    runs = [4, 4]
    for b in body:
        for sh in (6, 4, 2, 0):
            v = b >> sh & 3
            runs.append(v + 1)
            if v == 3:
                runs.append(1)
    runs += [4, 4]
    if len(runs) % 2 == 0:            # second closing run is low
        runs.append(1)
    return runs


def build(msgs, rng, rate=None, jitter=2, gap=None, lead_us=None, tail_us=None):
    """Return the list of (clock, value) changes and the total length."""
    rate = rate if rate is not None else rng.uniform(0.97, 1.03)
    # nominal edges, in us
    t = lead_us if lead_us is not None else rng.uniform(20, 60)
    edges = []
    for i, m in enumerate(msgs):
        if i:
            t += gap if gap is not None else rng.uniform(20, 80)
        for r in frame_units(m):
            edges.append(t)
            t += r
        edges.append(t)               # final fall to idle
    end_t = t + (tail_us if tail_us is not None else rng.uniform(20, 60))
    samples = []
    prev = -10**9
    for e in edges:
        s = e * U * rate + rng.uniform(-jitter, jitter)
        s = int(round(s))
        assert s > prev
        samples.append(s)
        prev = s
    changes = [(0, 0)]
    lvl = 0
    for s in samples:
        lvl ^= 1
        changes.append((s, lvl << 16))
    total = int(round(end_t * U * rate))
    return changes, total


def write(outdir, msgs, changes, total):
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, "SIGNAL.txt"), "w") as f:
        for c, v in changes:
            f.write(f"{c} {v:x}\n")
        f.write(f"{total} 0\n")
    with open(os.path.join(outdir, "MSGS.json"), "w") as f:
        json.dump([{"msg": m, "bits": 8 * len(m)} for m in msgs], f)


def random_msgs(rng, k):
    out = []
    for _ in range(k):
        n = rng.choice([1, 2, 3, rng.randint(1, 16), 16, rng.randint(1, 16)])
        kind = rng.random()
        if kind < 0.15:
            m = [0xFF] * n                 # all symbol 3: longest
        elif kind < 0.3:
            m = [0x00] * n                 # all symbol 0: shortest
        else:
            m = [rng.randrange(256) for _ in range(n)]
        out.append(m)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--count", type=int, default=12)
    ap.add_argument("--rate", type=float)
    ap.add_argument("--jitter", type=float, default=2)
    ap.add_argument("--gap", type=float)
    ap.add_argument("--msgs")
    a = ap.parse_args()
    rng = random.Random(a.seed)
    msgs = json.loads(a.msgs) if a.msgs else random_msgs(rng, a.count)
    changes, total = build(msgs, rng, a.rate, a.jitter, a.gap)
    write(a.outdir, msgs, changes, total)


if __name__ == "__main__":
    main()
