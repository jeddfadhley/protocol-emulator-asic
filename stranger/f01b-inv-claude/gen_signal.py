"""Test signals for f01b (TWO-OF-FOUR), written from TASK.md only.

    python3 gen_signal.py OUTDIR [--seed S] [--n K] [--rate R] [--jitter J]
                                 [--gapmax U] [--words N] [--corrupt KIND]

writes OUTDIR/SIGNAL.txt and OUTDIR/MSGS.json for stranger/kit/run_receive.py,
and prints what the spec's decoder (decode() below, a direct reading of the
"Errors" section) makes of the samples.
"""
import argparse
import json
import os
import random

T = 20          # samples per unit
PAT = {0: "LSSL", 1: "LSLS", 2: "SLSL", 3: "SLLS"}


def crc16(words):
    c = 0xFFFF
    for w in words:
        for byte in (w >> 8, w & 0xFF):
            c ^= byte << 8
            for _ in range(8):
                c = ((c << 1) ^ 0x1021) & 0xFFFF if c & 0x8000 else (c << 1) & 0xFFFF
    return c


def frame_runs(words, gap_units):
    """Runs (units) of one frame, starting with the START fall; the last is
    the END gap (high)."""
    runs = []
    groups = ["LLSS"]
    for w in list(words) + [crc16(words)]:
        for k in range(7, -1, -1):
            groups.append(PAT[(w >> (2 * k)) & 3])
    for g in groups:
        runs += [2 if c == "S" else 3 for c in g]
    runs += [2, 2, 3, gap_units]
    return runs


def samples_from_runs(lead, runs, rate, jitter, rng, tail):
    """Run 0 = idle high for `lead` samples, then runs alternating low/high.
    Edge times are nominal * rate plus uniform jitter (+-jitter samples)."""
    edges = []
    t = 0.0
    for u in runs:
        edges.append(t)
        t += u * T * rate
    # integer sample index of each edge (first sample of the new level)
    idx = []
    for e in edges:
        x = lead + e + rng.uniform(-jitter, jitter)
        idx.append(int(round(x)))
    end = idx[-1] + int(round(runs[-1] * T * rate)) + tail
    return idx, end


def write_signal(path, idx, end):
    level = 1
    lines = ["0 %x" % (1 << 16)]
    last = -1
    for i in idx:
        level ^= 1
        assert i > last, "edges collide"
        lines.append("%d %x" % (i, level << 16))
        last = i
    assert level == 1
    lines.append("%d %x" % (end, 1 << 16))
    open(path, "w").write("\n".join(lines) + "\n")


def read_samples(path):
    ch = [tuple(int(v, 16) if k else int(v) for k, v in enumerate(l.split()[:2]))
          for l in open(path) if l.strip()]
    out = []
    for (c0, v), (c1, _) in zip(ch, ch[1:]):
        out += [v >> 16 & 1] * (c1 - c0)
    return out


def decode(s):
    """The spec's receiver (TASK.md, Errors), on a list of LINE samples."""
    if not s:
        return []
    runs = []
    for b in s:
        if runs and runs[-1][0] == b:
            runs[-1][1] += 1
        else:
            runs.append([b, 1])
    if runs[0][0] == 0 or runs[-1][0] == 0:
        return "error: run 0 or last run low"

    def cls(n):
        return "S" if 33 <= n <= 47 else "L" if 53 <= n <= 67 else None
    msgs = []
    i = 1
    while i < len(runs):
        groups = []
        first = True
        while True:
            if len(runs) - i < 4:
                return "error: cut off"
            r = runs[i:i + 4]
            c = [cls(x[1]) for x in r]
            if None in c[:3]:
                return "error: no class"
            if c[:3] == ["S", "S", "L"] and not first:
                if r[3][1] < 160:
                    return "error: gap"
                i += 4
                break
            if c[3] is None:
                return "error: no class run 4"
            p = "".join(c)
            if first:
                if p != "LLSS":
                    return "error: no START"
            else:
                inv = {v: k for k, v in PAT.items()}
                if p not in inv:
                    return "error: illegal group"
                groups.append(inv[p])
            first = False
            i += 4
        if len(groups) % 8 or not 16 <= len(groups) <= 72:
            return "error: length"
        words = []
        for k in range(0, len(groups), 8):
            w = 0
            for g in groups[k:k + 8]:
                w = w << 2 | g
            words.append(w)
        if crc16(words[:-1]) != words[-1]:
            return "error: crc"
        msgs.append(words[:-1])
    return msgs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--n", type=int, default=0, help="messages (0: random 8..16)")
    ap.add_argument("--rate", type=float, default=None, help="duration factor (default random 0.97..1.03)")
    ap.add_argument("--jitter", type=float, default=2.0)
    ap.add_argument("--gapmax", type=float, default=30.0, help="largest END gap, units")
    ap.add_argument("--words", type=int, default=0, help="words per message (0: random 1..8)")
    ap.add_argument("--runs", help="explicit run list (samples) after the idle, comma separated; "
                                    "overrides everything (for boundary tests)")
    ap.add_argument("--msgs", help="MSGS.json content to write with --runs")
    a = ap.parse_args()
    rng = random.Random(a.seed)
    os.makedirs(a.out, exist_ok=True)
    sig = os.path.join(a.out, "SIGNAL.txt")
    if a.runs:
        runs = [int(x) for x in a.runs.split(",")]
        idx, t = [], 300
        for r in runs:
            idx.append(t)
            t += r
        write_signal(sig, idx, t + 400)
        items = json.loads(a.msgs) if a.msgs else []
    else:
        n = a.n or rng.randint(8, 16)
        rate = a.rate if a.rate is not None else rng.uniform(0.97, 1.03)
        msgs = []
        for _ in range(n):
            k = a.words or rng.randint(1, 8)
            kind = rng.random()
            msgs.append([rng.choice([0, 0xFFFF, 0x5555, 0xAAAA]) if kind < 0.2
                         else rng.randrange(65536) for _ in range(k)])
        runs = []
        for m in msgs:
            runs += frame_runs(m, rng.uniform(10, a.gapmax))
        lead = rng.randint(1, 500)
        idx, end = samples_from_runs(lead, runs[:-1] + [runs[-1]], rate, a.jitter, rng, 0)
        write_signal(sig, idx, end)
        items = [{"msg": m, "bits": 16 * len(m)} for m in msgs]
        print(f"rate {rate:.4f}, {n} messages, {end} samples")
    json.dump(items, open(os.path.join(a.out, "MSGS.json"), "w"))
    got = decode(read_samples(sig))
    ok = got == [it["msg"] for it in items]
    print("spec decoder:", "matches MSGS.json" if ok else f"{got!r}")


if __name__ == "__main__":
    main()
