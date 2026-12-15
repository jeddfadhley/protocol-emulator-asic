"""Test-signal generator for RUNTRIT (written from TASK.md only).

    python3 stranger/f03a/sig.py OUTDIR SEED [--rate R] [--jitter J] [--n N]
        random messages; rate factor R (default: random in 0.97..1.03),
        edge jitter up to +-J samples (default 2), N messages (default 8..16)
    python3 stranger/f03a/sig.py OUTDIR --runs "200,80,110,..." --gap 1000
        one frame from explicit run lengths (START first), for boundary tests

Writes OUTDIR/SIGNAL.txt and OUTDIR/MSGS.json for stranger/kit/run_receive.py.
"""
import argparse
import json
import os
import random

NOM = {0: 50, 1: 80, 2: 110}
START = 200


def crc8(data):
    c = 0
    for d in data:
        c ^= d
        for _ in range(8):
            c = ((c << 1) ^ 0x07) & 0xFF if c & 0x80 else (c << 1) & 0xFF
    return c


def trits(msg):
    bits = []
    for byte in list(msg) + [crc8(msg)]:
        bits += [(byte >> (7 - i)) & 1 for i in range(8)]
    while len(bits) % 3:
        bits.append(0)
    out = []
    for i in range(0, len(bits), 3):
        v = 4 * bits[i] + 2 * bits[i + 1] + bits[i + 2]
        out += [v // 3, v % 3]
    return out


def frame_runs(msg):
    return [START] + [NOM[t] for t in trits(msg)]


def render(durations, rate, jitter, rng):
    """durations: alternating low/high run lengths, starting with low idle.
    Returns the sample list (ui_in[0] -> bit 16) from scaled, jittered edges."""
    t, edges = 0.0, []
    for d in durations[:-1]:
        t += d * rate
        edges.append(t + (rng.uniform(-jitter, jitter) if jitter else 0))
    edges = [round(e) for e in edges]
    for a, b in zip(edges, edges[1:]):
        assert b > a
    total = round(sum(durations) * rate)
    return edges, total


def write(outdir, edges, total, msgs):
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, "SIGNAL.txt"), "w") as f:
        f.write("0 000000\n")
        level = 0
        for e in edges:
            level ^= 1
            f.write(f"{e} {level << 16:06x}\n")
        f.write(f"{total} {level << 16:06x}\n")
    with open(os.path.join(outdir, "MSGS.json"), "w") as f:
        json.dump([{"msg": m, "bits": 8 * len(m)} for m in msgs], f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir")
    ap.add_argument("seed", nargs="?", type=int, default=1)
    ap.add_argument("--rate", type=float)
    ap.add_argument("--jitter", type=float, default=2.0)
    ap.add_argument("--n", type=int)
    ap.add_argument("--runs")
    ap.add_argument("--gap", type=int, default=1000)
    ap.add_argument("--mingap", action="store_true", help="every gap at the sender minimum 500")
    a = ap.parse_args()
    rng = random.Random(a.seed)
    if a.runs:
        runs = [int(x) for x in a.runs.split(",")]
        durs = [300] + runs + [a.gap]
        edges, total = render(durs, 1.0, 0, rng)
        write(a.outdir, edges, total, [])
        return
    rate = a.rate if a.rate is not None else rng.uniform(0.97, 1.03)
    n = a.n or rng.randint(8, 16)
    msgs = []
    for _ in range(n):
        k = rng.choice([1, 15, rng.randint(1, 15)])
        style = rng.random()
        if style < 0.1:
            m = [0] * k
        elif style < 0.2:
            m = [255] * k
        else:
            m = [rng.randrange(256) for _ in range(k)]
        msgs.append(m)
    durs = [rng.randint(0, 3000) + 10]
    for i, m in enumerate(msgs):
        durs += frame_runs(m)
        gap = 500 if a.mingap else rng.choice([500, 1000, rng.randint(500, 3000)])
        durs.append(gap)
    durs[-1] = max(durs[-1], rng.randint(500, 2000))
    edges, total = render(durs, rate, a.jitter, rng)
    write(a.outdir, edges, total, msgs)
    print(f"rate {rate:.4f}, {n} messages, {total} clocks")


if __name__ == "__main__":
    main()
