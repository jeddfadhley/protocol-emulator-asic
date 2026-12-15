"""Strict SKEW-PAIR decoder, written from TASK.md only, to check a trace.

    python3 stranger/f11b/check.py MSGS.json TRACE.txt START [--quiet]

TRACE is run_tx.py's --trace output; START is the clock at which setup()
returned (run_tx.py prints it): sample 0 of the judged capture. Decodes
every message and compares with MSGS.json; exits non-zero on any error.
Also reports the worst edge-time error against the ideal grid of the
measured unit, in samples.
"""
import json
import math
import sys


def crc8(bs):
    c = 0xFF
    for b in bs:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ 0x31) & 0xFF if c & 0x80 else (c << 1) & 0xFF
    return c


def load_edges(path, start):
    changes = []
    for line in open(path):
        n, v = line.split()
        changes.append((int(n), int(v, 16)))
    # level at capture start
    lvl = None
    for n, v in changes:
        if n <= start:
            lvl = v
    edges = []
    prev = lvl
    for n, v in changes:
        if n <= start:
            continue
        for w in (0, 1):
            if (prev >> w ^ v >> w) & 1:
                edges.append((n - start, w, (v >> w) & 1))
        prev = v
    edges.sort(key=lambda e: (e[0], e[1]))
    return lvl & 3, edges


def is_units(d, k, S):
    return abs(48 * d - 4 * k * S) <= S


def decode(lvl0, edges):
    if lvl0 != 3:
        raise ValueError("sample 0 not idle")
    out, i, last_end, worst = [], 0, None, 0
    while i < len(edges):
        if last_end is not None and edges[i][0] - last_end < 1000:
            raise ValueError(f"gap {edges[i][0] - last_end} < 1000 at {edges[i][0]}")
        ann = edges[i:i + 4]
        if len(ann) < 4 or [(w, l) for _, w, l in ann] != [(0, 0), (1, 0), (0, 1), (1, 1)]:
            raise ValueError(f"bad announce at {edges[i][0]}: {ann}")
        t0 = ann[0][0]
        S = ann[3][0] - t0
        if not 570 <= S <= 1870:
            raise ValueError(f"S={S}")
        for a, b in zip(ann, ann[1:]):
            if not is_units(b[0] - a[0], 4, S):
                raise ValueError(f"announce interval {b[0] - a[0]} not 4 units (S={S})")
        Uf = S / 12
        for k, e in enumerate(ann):
            worst = max(worst, abs(e[0] - t0 - 4 * k * Uf))
        i += 4
        prev_lead = ann[3][0]
        bits, K, c = [], None, 0
        while K is None or c < K:
            if i + 1 >= len(edges):
                raise ValueError("cut off")
            lead, lag = edges[i], edges[i + 1]
            if not is_units(lead[0] - prev_lead, 6, S):
                raise ValueError(f"cell {c}: lead {lead[0] - prev_lead} not 6 units")
            if lag[1] == lead[1]:
                raise ValueError(f"cell {c}: lag on same wire")
            d = lag[0] - lead[0]
            Ls = [L for L in (1, 2, 3, 4) if is_units(d, L, S)]
            if len(Ls) != 1:
                raise ValueError(f"cell {c}: lag {d} not 1..4 units")
            worst = max(worst, abs(lead[0] - t0 - (18 + 6 * c) * Uf),
                        abs(lag[0] - t0 - (18 + 6 * c + Ls[0]) * Uf))
            v = 4 * lead[1] + Ls[0] - 1
            bits += [(v >> 2) & 1, (v >> 1) & 1, v & 1]
            prev_lead = lead[0]
            i += 2
            c += 1
            if K is None and len(bits) >= 4:
                N = int("".join(map(str, bits[:4])), 2)
                K = math.ceil((12 + 8 * N) / 3)
                K += K % 2
        N = int("".join(map(str, bits[:4])), 2)
        data = [int("".join(map(str, bits[4 + 8 * j:12 + 8 * j])), 2) for j in range(N)]
        C = int("".join(map(str, bits[4 + 8 * N:12 + 8 * N])), 2)
        if any(bits[12 + 8 * N:]):
            raise ValueError("padding bit is 1")
        if C != crc8([N] + data):
            raise ValueError(f"CRC {C:02x} != {crc8([N] + data):02x}")
        last_end = edges[i - 1][0]
        # both wires high at the end?
        out.append({"data": data, "U": Uf, "K": K, "t0": t0, "end": last_end})
    return out, worst


def main():
    msgs = [it["msg"] for it in json.load(open(sys.argv[1]))]
    lvl0, edges = load_edges(sys.argv[2], int(sys.argv[3]))
    got, worst = decode(lvl0, edges)
    ok = [g["data"] for g in got] == [m["data"] for m in msgs]
    if "--quiet" not in sys.argv:
        for g in got:
            print(f"t0={g['t0']} end={g['end']} U={g['U']:.2f} K={g['K']} data={g['data']}")
    print(f"{len(got)} messages decoded, match={ok}, worst edge offset {worst:.2f} samples")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
