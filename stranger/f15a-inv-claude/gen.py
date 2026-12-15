"""TURNSTILE sender, written from TASK.md, for testing the receiver.

    python3 gen.py OUTDIR [--seed S] [--n N] [--rate R] [--jitter J]
                          [--gap G] [--corner fast|slow] [--maxlen]

Writes OUTDIR/SIGNAL.txt and OUTDIR/MSGS.json for stranger/kit/run_receive.py.
Timing: every nominal duration x rate (rate in 0.97..1.03, random per signal
unless given), each edge moved by a random -J..+J samples (J <= 2), gaps
drawn 800..G samples nominal. Edges are rounded to whole samples.
"""
import argparse
import json
import os
import random

U = 50


def check_byte(data):
    c = 0x5A
    for b in data:
        c = ((c << 1) | (c >> 7)) & 0xFF
        c ^= b
    return c


assert check_byte([1, 2, 3]) == 0xD1 and check_byte([165]) == 0x11


def message_edges(data):
    """Nominal edges of one message: list of (time from START, level after)."""
    syms = []
    for b in list(data) + [check_byte(data)]:
        for k in (6, 4, 2, 0):
            syms.append((b >> k) & 3)
    t, level = 0, 1
    edges = [(0, 1)]                      # START: rise
    last_dir = 1
    for s in syms:
        d, lng = s >> 1, s & 1
        if d == last_dir:                 # same direction as previous START/DATA edge: TURN
            t += U
            level ^= 1
            edges.append((t, level))
        t += (3 if lng else 2) * U
        level ^= 1
        assert level == d
        edges.append((t, level))
        last_dir = d
    if level == 1:
        t += U
        level = 0
        edges.append((t, 0))
    return edges


def build(msgs, rng, rate, jitter, gapmax, lead=500, tail=None):
    times = []                            # nominal absolute edge times
    t = lead
    for i, m in enumerate(msgs):
        e = message_edges(m)
        times += [(t + dt, lv) for dt, lv in e]
        t += e[-1][0] + rng.randint(800, gapmax)
    end = t if tail is None else times[-1][0] + tail
    real = []
    prev = 0
    for nt, lv in times:
        x = round(nt * rate + rng.uniform(-jitter, jitter))
        assert x > prev
        real.append((x, lv))
        prev = x
    total = max(round(end * rate), real[-1][0] + 400)
    return real, total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--n", type=int, default=0)
    ap.add_argument("--rate", type=float)
    ap.add_argument("--jitter", type=float, default=2.0)
    ap.add_argument("--gap", type=int, default=2000)
    ap.add_argument("--minlen", type=int, default=1)
    ap.add_argument("--maxlen", type=int, default=15)
    ap.add_argument("--tail", type=int)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    n = a.n or rng.randint(8, 16)
    msgs = [[rng.randrange(256) for _ in range(rng.randint(a.minlen, a.maxlen))] for _ in range(n)]
    if a.seed % 3 == 0:                   # some edge-case bytes
        msgs[0] = [0] * len(msgs[0])
        msgs[-1] = [255] * len(msgs[-1])
    rate = a.rate if a.rate is not None else rng.uniform(0.97, 1.03)
    edges, total = build(msgs, rng, rate, a.jitter, a.gap, tail=a.tail)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "SIGNAL.txt"), "w") as f:
        f.write("0 000000\n")
        for x, lv in edges:
            f.write(f"{x} {lv << 16:06x}\n")
        f.write(f"{total} 000000\n")
    with open(os.path.join(a.out, "MSGS.json"), "w") as f:
        json.dump([{"msg": m, "bits": 8 * len(m)} for m in msgs], f)
    print(f"{n} messages, rate {rate:.4f}, {total} clocks")


if __name__ == "__main__":
    main()
