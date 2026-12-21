"""Test signals for SEESAW, written from TASK.md, with an independent reference
decoder (TASK.md, "Receiver procedure").  gen_signal.py OUTBASE SEED MODE
MODE: rand | fast | slow | short | zeros | ff | limit30 | limit150 | err"""
import json
import random
import sys


def crc(bs):
    c = 0xFF
    for b in bs:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ 0x1D if c & 0x80 else c << 1) & 255
    return c


def digits(bs):
    return [b >> s & 3 for b in bs for s in (6, 4, 2, 0)]


def bursts(m, badcrc=0, lev=(0, 0)):
    """[(wire, count)] of one frame that starts at levels lev."""
    d = [m["tag"] >> 2, m["tag"] & 3] + digits(m["data"] + [crc([m["tag"]] + m["data"]) ^ badcrc])
    out, tog = [], list(lev)
    for i, v in enumerate(d):
        out.append((i & 1, v + 1))
        tog[i & 1] ^= v + 1 & 1
    for i in (len(d), len(d) + 1):
        out.append((i & 1, 5 if tog[i & 1] else 6))
    return out


def decode(edges):
    """Reference receiver: edges = [(t, wire)] -> (messages of the good frames)."""
    frames, out, lev = [], [], [0, 0]
    for i, (t, w) in enumerate(edges):
        if i == 0 or t - edges[i - 1][0] > 150:
            frames.append([])
        frames[-1].append(w)
    for f in frames:
        bs, ok = [], True
        for w in f:
            lev[w] ^= 1
            if bs and bs[-1][0] == w:
                bs[-1][1] += 1
                bs[-1][2] = lev[w]
            else:
                bs.append([w, 1, lev[w]])
        j = next((i for i, b in enumerate(bs) if b[1] >= 5), None)
        if f[0] or j is None or len(bs) != j + 2 or any(b[1] not in (5, 6) or b[2] for b in bs[j:]):
            continue
        if j < 6 or j > 62 or (j - 2) % 4:
            continue
        d = [b[1] - 1 for b in bs[:j]]
        by = [64 * d[i] + 16 * d[i + 1] + 4 * d[i + 2] + d[i + 3] for i in range(2, j, 4)]
        T = 4 * d[0] + d[1]
        if crc([T] + by[:-1]) == by[-1]:
            out.append({"tag": T, "data": by[:-1]})
    return out


def make(seed, mode):
    r = random.Random(f"{seed}{mode}")
    k = r.randint(8, 16)
    msgs = [{"tag": r.randrange(16), "data": [r.choice([0, 255, r.randrange(256), r.randrange(256)])
             for _ in range(r.choice([0, 1, 2, 3, 14, r.randrange(15)]))]} for _ in range(k)]
    if mode in ("short", "zeros", "ff"):
        for m in msgs:
            m["data"] = [] if mode == "short" else [0 if mode == "zeros" else 255] * 14
            m["tag"] = {"zeros": 0, "ff": 15}.get(mode, m["tag"])
    rate = {"fast": .97, "slow": 1.03, "zeros": .97, "ff": 1.03}.get(mode) or r.uniform(.97, 1.03)
    edges, t, lev = [], r.randint(1, 3000), [0, 0]
    for m in msgs:
        bs = bursts(m, 0, lev)
        if mode == "err" and r.random() < .6:
            kind = r.randrange(7)
            if kind == 0:
                bs = bursts(m, 1 << r.randrange(8), lev)
            elif kind == 1:
                bs = bs[:r.randint(1, len(bs) - 1)]
            elif kind == 2:
                i = r.randrange(len(bs))
                bs[i] = (bs[i][0], max(1, bs[i][1] + r.choice([-1, 1, 2, 4])))
            elif kind == 3:
                bs = [(1 - w, c) for w, c in bs]
            elif kind == 4:
                bs.append((bs[-1][0] ^ 1, r.randint(1, 6)))
            elif kind == 5:
                bs.insert(0, (1, r.randint(1, 8)))
            else:
                i = r.randrange(len(bs))
                w0 = bs[i][0]
                bs = bs[:i] + [(w ^ 1, c) for w, c in bs[i + 2:]] if w0 and i else bs[:i] + bs[i + 2:]
        for w, c in bs:
            lev[w] ^= c & 1
            for _ in range(c):
                edges.append((t, w))
                t += {"limit30": 30, "limit150": 150}.get(mode, 50 * rate)
        t -= 50 * rate if not mode.startswith("limit") else 0
        gap = r.choice([1000, 2500, r.randint(1000, 2500)])
        if mode in ("limit30", "err") and r.random() < .5:
            gap = 520
        t += gap * rate
    if not mode.startswith("limit"):
        edges = [(round(t + r.choice([-2, 2, r.uniform(-2, 2)])), w) for t, w in edges]
    edges = [(max(1, int(t)), w) for t, w in edges]
    truth = decode(edges)
    if mode != "err":
        assert truth == msgs, (truth, msgs)
    return edges, truth, edges[-1][0] + r.choice([1, 100, 5000])


def write(base, seed, mode):
    edges, truth, total = make(seed, mode)
    v = 0
    with open(base + ".txt", "w") as f:
        f.write("0 000000\n")
        for t, w in edges:
            v ^= 1 << 16 + w
            f.write(f"{t} {v:06x}\n")
        f.write(f"{max(total, edges[-1][0] + 1)} 000000\n")
    with open(base + ".json", "w") as f:
        json.dump([{"msg": m, "bits": 4 + 8 * len(m["data"])} for m in truth], f)
    return len(truth)


if __name__ == "__main__":
    print(write(sys.argv[1], int(sys.argv[2]), sys.argv[3]), "messages")
