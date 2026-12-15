"""Test signal generator for SEESAW, written from TASK.md (my own; no judge here).

    python3 mksig.py OUTDIR SEED [corner] [--bad]

Writes OUTDIR/sig.txt and OUTDIR/msgs.json for run_receive.py. corner:
fast | slow | nominal | random (default). --bad mixes in frames with errors
(bad CRC, first burst on B, bad length, bad end bursts, cut-off frame),
which must yield no message. A reference decoder (the spec's receiver
procedure) checks the signal before it is written.
"""
import json
import os
import random
import sys


def crc8(bs):
    c = 0xFF
    for b in bs:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ 0x1D) if c & 0x80 else c << 1
            c &= 0xFF
    return c


assert crc8([0x09]) == 0x31 and crc8([0x31, 0x32, 0x33]) == 0x9D


def digits_of(tag, data, c=None):
    if c is None:
        c = crc8([tag] + data)
    ds = [tag >> 2 & 3, tag & 3]
    for b in data + [c]:
        ds += [b >> 6 & 3, b >> 4 & 3, b >> 2 & 3, b & 3]
    return ds


def frame_bursts(ds, levels, first_wire=0, end=True, end_counts=None):
    """List of (wire, count). levels: [a, b] at frame start (updated)."""
    bursts, w = [], first_wire
    lv = list(levels)
    for d in ds:
        bursts.append((w, d + 1))
        lv[w] ^= (d + 1) & 1
        w ^= 1
    if end:
        for i in range(2):
            n = 5 if lv[w] else 6
            if end_counts:
                n = end_counts[i]
            bursts.append((w, n))
            lv[w] ^= n & 1
            w ^= 1
    levels[:] = lv
    return bursts


def decode(samples):
    """The spec's receiver procedure, exactly."""
    edges, prev = [], samples[0]
    for t in range(1, len(samples)):
        v = samples[t]
        for wbit in (0, 1):
            if (v ^ prev) >> wbit & 1:
                edges.append((t, wbit))
        prev = v
    frames, cur = [], []
    for i, e in enumerate(edges):
        if cur and e[0] - cur[-1][0] > 150:
            frames.append(cur)
            cur = []
        cur.append(e)
    if cur:
        frames.append(cur)
    out, lv = [], [0, 0]
    for fr in frames:
        bursts = []
        for t, w in fr:
            lv[w] ^= 1
            if bursts and bursts[-1][0] == w:
                bursts[-1][1] += 1
                bursts[-1][2] = lv[w]
            else:
                bursts.append([w, 1, lv[w]])
        if bursts[0][0] != 0:
            continue
        j = next((i for i, b in enumerate(bursts) if b[1] >= 5), None)
        if j is None or j + 2 != len(bursts):
            continue
        if any(b[1] not in (5, 6) or b[2] != 0 for b in bursts[j:]):
            continue
        ds = [b[1] - 1 for b in bursts[:j]]
        D = len(ds)
        if D < 6 or D > 62 or (D - 2) % 4:
            continue
        tag = 4 * ds[0] + ds[1]
        bs = [64 * ds[i] + 16 * ds[i + 1] + 4 * ds[i + 2] + ds[i + 3] for i in range(2, D, 4)]
        if crc8([tag] + bs[:-1]) != bs[-1]:
            continue
        out.append({"tag": tag, "data": bs[:-1]})
    return out


def build(rng, corner="random", bad=False, nmsg=None):
    scale = {"fast": 0.97, "slow": 1.03, "nominal": 1.0}.get(corner) or rng.uniform(0.97, 1.03)
    jit = 0 if corner == "nominal" else 2
    nmsg = nmsg or rng.randint(8, 16)
    msgs, plan = [], []
    for i in range(nmsg):
        n = rng.choice([0, 14, rng.randint(0, 14)])
        m = {"tag": rng.randint(0, 15), "data": [rng.randint(0, 255) for _ in range(n)]}
        msgs.append(m)
        if bad and rng.random() < 0.5:
            plan.append((rng.choice(["crc", "firstB", "len", "endcount", "endlevel", "cut", "extra"]),
                         {"tag": rng.randint(0, 15), "data": [rng.randint(0, 255) for _ in range(rng.randint(0, 3))]}))
        plan.append(("ok", m))
    edges, t, levels = [], 0.0, [0, 0]
    t = rng.uniform(5, 300)
    for kind, m in plan:
        ds = digits_of(m["tag"], m["data"])
        first, end, ec = 0, True, None
        if kind == "crc":
            ds = digits_of(m["tag"], m["data"], crc8([m["tag"]] + m["data"]) ^ 0x10)
        elif kind == "firstB":
            first = 1
        elif kind == "len":
            ds = ds + [1, 2]             # D - 2 no longer divisible by 4
        elif kind == "endcount":
            ec = [4 + 3, 6]
        elif kind == "cut":
            ds, end = ds[:5], False
        bursts = frame_bursts(ds, levels, first, end, ec)
        if kind == "endlevel":
            # an end burst that leaves its wire at 1: replace last burst count
            w, n = bursts[-1]
            bursts[-1] = (w, 5 if n == 6 else 6)
            levels[w] ^= 1
        if kind == "extra":
            w, n = bursts[-1]
            bursts.append((1 - w, 2))
            levels[1 - w] ^= 0
        first_edge = True
        for w, n in bursts:
            for _ in range(n):
                if not first_edge:
                    t += 50 * scale
                first_edge = False
                edges.append((t, w))
        t += rng.uniform(1000, 2500) * scale
    # jitter each edge +-2 samples, keep order
    stamps = []
    for (tt, w) in edges:
        stamps.append((int(round(tt + rng.uniform(-jit, jit))) + 1, w))
    total = stamps[-1][0] + rng.choice([1, 50, 2000])
    samples = [0] * total
    lv, k = [0, 0], 0
    v = 0
    for s in range(total):
        while k < len(stamps) and stamps[k][0] == s:
            v ^= 1 << (16 + stamps[k][1])
            k += 1
        samples[s] = v
    # final levels must be idle 0 for a valid capture
    assert samples[-1] & 0x30000 == 0
    return samples, msgs


def main():
    out, seed = sys.argv[1], int(sys.argv[2])
    corner = sys.argv[3] if len(sys.argv) > 3 and not sys.argv[3].startswith("--") else "random"
    bad = "--bad" in sys.argv
    rng = random.Random(seed)
    samples, msgs = build(rng, corner, bad)
    ref = decode([s >> 16 & 3 for s in samples])
    assert ref == msgs, (ref, msgs)
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "sig.txt"), "w") as f:
        last = None
        for i, v in enumerate(samples):
            if v != last:
                f.write(f"{i} {v:x}\n")
                last = v
        f.write(f"{len(samples)} 0\n")
    with open(os.path.join(out, "msgs.json"), "w") as f:
        json.dump([{"msg": m, "bits": 4 + 8 * len(m["data"])} for m in msgs], f)
    print(f"{len(msgs)} msgs, {len(samples)} samples")


if __name__ == "__main__":
    main()
