"""Test-signal generator for f11a (STAIRCASE-RUNS), written from TASK.md.

    python3 stranger/f11a/gen.py OUTDIR SEED [options]

writes OUTDIR/SIGNAL.txt and OUTDIR/MSGS.json for stranger/kit/run_receive.py,
and checks the signal with ref_decode() (a direct reading of the spec's
"Errors" and "Timing tolerance" sections) before writing it.
"""
import argparse
import json
import os
import random


def crc8(data):
    c = 0
    for b in data:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ 0x07) & 0xFF if c & 0x80 else (c << 1) & 0xFF
    return c


def runs_units(msg):
    n = len(msg)
    seq = [n - 1] + list(msg) + [crc8([n - 1] + list(msg))]
    digits = [(n - 1) >> 2 & 3, (n - 1) & 3]
    for b in seq[1:]:
        digits += [b >> 6 & 3, b >> 4 & 3, b >> 2 & 3, b & 3]
    assert len(digits) == 4 * n + 6
    return [8, 4, 2, 2] + [d + 2 for d in digits] + [6]


def ref_decode(samples):
    """Spec decoder: returns (messages, error or None)."""
    if samples[0] & 1:
        return [], "sample 0 high"
    edges = [i for i in range(1, len(samples)) if (samples[i] ^ samples[i - 1]) & 1]
    msgs, i, last_end = [], 0, None
    while i < len(edges):
        if last_end is not None and edges[i] - last_end < 1000:
            return msgs, "gap"
        if i + 4 >= len(edges):
            return msgs, "cut off"
        e = edges[i:i + 5]
        S = e[4] - e[0]
        if not 600 <= S <= 2700:
            return msgs, f"S={S}"

        def units(nn, ks):
            for k in ks:
                if abs(64 * nn - 4 * k * S) <= S:
                    return k
            return None
        for j, k in enumerate((8, 4, 2, 2)):
            if units(e[j + 1] - e[j], (k,)) != k:
                return msgs, "staircase"
        i += 4
        digits = []
        while True:
            if i + 1 >= len(edges):
                return msgs, "cut off"
            nn = edges[i + 1] - edges[i]
            k = units(nn, (2, 3, 4, 5, 6))
            high = len(digits) % 2 == 0
            if k == 6 and high:
                i += 1
                break
            if k is None or k == 6:
                return msgs, f"run {nn} (S={S})"
            digits.append(k - 2)
            i += 1
        if len(digits) < 6 or len(digits) % 4 != 2:
            return msgs, "digit count"
        nm1 = digits[0] * 4 + digits[1]
        bs = [digits[j] << 6 | digits[j + 1] << 4 | digits[j + 2] << 2 | digits[j + 3]
              for j in range(2, len(digits), 4)]
        if len(bs) != nm1 + 2:
            return msgs, "digit count"
        if crc8([nm1] + bs[:-1]) != bs[-1]:
            return msgs, "crc"
        msgs.append(bs[:-1])
        last_end = edges[i]
        i += 1
    return msgs, None


def make(msgs, rng, unit=None, rate=None, jitter=2, gap=None, lead=None, tail=None, move=None):
    """Edge list -> samples. Per message: U in 40..160 (or `unit`), all
    durations scaled by `rate` (0.97..1.03), each edge moved by up to
    +-`jitter` samples, gaps >= 1000."""
    edges, edges_per = [], []
    t = lead + 3 if lead is not None else rng.randint(3, 3000)
    for m in msgs:
        u = unit if unit is not None else rng.uniform(40, 160)
        r = rate if rate is not None else rng.uniform(0.97, 1.03)
        pos = 0.0
        nominal = [0.0]
        for k in runs_units(m):
            pos += k * u * r
            nominal.append(pos)
        es = [t + round(p) + rng.randint(-jitter, jitter) for p in nominal]
        if edges and es[0] - edges[-1] < 1000 and (gap is None or gap >= 1000):
            es[0] = edges[-1] + 1000          # jitter must not break the gap
        if move and move[0] == len(edges_per):
            es[move[1]] += move[2]            # deliberately bad timing
        edges_per.append(es)
        edges += es
        g = gap if gap is not None else rng.choice([1000, 1001, rng.randint(1000, 5000),
                                                    rng.randint(1000, 200000)])
        t = edges[-1] + g
    end = edges[-1] + (tail if tail is not None else rng.randint(1, 3000))
    return edges, end


def write(outdir, msgs, edges, end, invalid_ok=False):
    os.makedirs(outdir, exist_ok=True)
    samples = [0] * end
    lvl = 0
    for a, b in zip(edges, edges[1:] + [end]):
        lvl ^= 1
        for i in range(a, b):
            samples[i] = lvl
    got, err = ref_decode(samples)
    if invalid_ok:
        print("ref_decode:", err, json.dumps(got))
        msgs = got                     # MSGS.json: what a receiver may return
    elif err or got != msgs:
        raise SystemExit(f"generator bug: ref_decode -> {err}, {got == msgs}")
    with open(os.path.join(outdir, "SIGNAL.txt"), "w") as f:
        f.write("0 0\n")
        lvl = 0
        for e in edges:
            lvl ^= 1
            f.write(f"{e} {lvl << 16:x}\n")
        f.write(f"{end} 0\n")
    with open(os.path.join(outdir, "MSGS.json"), "w") as f:
        json.dump([{"msg": m, "bits": 8 * len(m)} for m in msgs], f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir")
    ap.add_argument("seed", type=int)
    ap.add_argument("--count", type=int)
    ap.add_argument("--unit", type=float)
    ap.add_argument("--rate", type=float)
    ap.add_argument("--jitter", type=int, default=2)
    ap.add_argument("--gap", type=int)
    ap.add_argument("--lead", type=int)
    ap.add_argument("--tail", type=int)
    ap.add_argument("--msgs", help="JSON list of messages")
    ap.add_argument("--move", type=int, nargs=3, metavar=("MSG", "EDGE", "DELTA"),
                    help="move edge EDGE of message MSG by DELTA samples")
    ap.add_argument("--invalid-ok", action="store_true")
    a = ap.parse_args()
    rng = random.Random(a.seed)
    if a.msgs:
        msgs = json.loads(a.msgs)
    else:
        k = a.count or rng.randint(8, 16)
        msgs = []
        for _ in range(k):
            n = rng.choice([1, 16, rng.randint(1, 16)])
            msgs.append([rng.choice([0, 255, rng.randint(0, 255)]) for _ in range(n)])
    edges, end = make(msgs, rng, a.unit, a.rate, a.jitter, a.gap, a.lead, a.tail, a.move)
    write(a.outdir, msgs, edges, end, a.invalid_ok)
    print(f"{len(msgs)} messages, {end} samples")


if __name__ == "__main__":
    main()
