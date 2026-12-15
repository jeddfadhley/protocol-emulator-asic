"""SEESAW test-signal generator + reference decoder (from TASK.md only).

python3 gen.py OUTDIR SEED [MODE]
MODE: random (default), fast (u=50 every cell), slow (u=200 every cell),
      mixed (u alternates 50/200 cell to cell), edge (u random, max jitter,
      ratios pushed toward the window edges the sender may use: jitter only).
Writes OUTDIR/sig_<mode>_<seed>.txt and msgs_<mode>_<seed>.json.
"""
import json
import os
import random
import sys

TABLE = {0: (3, 1), 1: (4, 3), 2: (3, 4), 3: (1, 3)}


def check_byte(data):
    c = 0xA5
    for d in data:
        c = (((c << 1) | (c >> 7)) & 0xFF) ^ d
    return c


def cells_of(byte):
    return [(byte >> s) & 3 for s in (6, 4, 2, 0)]


def build(msgs, rng, mode):
    """Ideal edge times (float samples) -> list of (time, level)."""
    edges = []
    t = rng.uniform(500, 3000)               # idle before the first message
    for m in msgs:
        u = pick_u(rng, mode, 0)
        edges.append((t, 1)); t += 2 * u; edges.append((t, 0))
        k = 0
        for byte in m + [check_byte(m)]:
            for v in cells_of(byte):
                u = pick_u(rng, mode, k); k += 1
                a, b = TABLE[v]
                t += a * u; edges.append((t, 1))
                t += b * u; edges.append((t, 0))
        t += rng.choice([1250, 1300, rng.uniform(1250, 6000)])   # GAP >= 25 us
    end = t
    return edges, end


def pick_u(rng, mode, k):
    if mode == "fast":
        return 50.0
    if mode == "slow":
        return 200.0
    if mode == "mixed":
        return 50.0 if k % 2 else 200.0
    return rng.uniform(50, 200)


def sample(edges, end, rng, jitter):
    """Jitter each edge by up to +-jitter samples and round to samples."""
    pts = [(round(t + rng.uniform(-jitter, jitter)), lv) for t, lv in edges]
    n = round(end)
    s = [0] * n
    for (t0, lv), (t1, _) in zip(pts, pts[1:] + [(n, 0)]):
        for i in range(t0, t1):
            s[i] = lv
    return s


def decode(s):
    """TASK.md 'Receiver procedure', literally. Returns messages or raises."""
    if s and s[0]:
        raise ValueError("LINE high at sample 0")
    runs = []                                 # (level, length, reaches_end)
    i = 0
    while i < len(s):
        j = i
        while j < len(s) and s[j] == s[i]:
            j += 1
        runs.append((s[i], j - i, j == len(s)))
        i = j
    msgs = []
    k = 1 if runs and runs[0][0] == 0 else 0
    while k < len(runs):
        lv, hl, end = runs[k]
        assert lv == 1
        if end:
            raise ValueError("cut off")
        if not 40 <= hl <= 999:
            raise ValueError(f"header {hl}")
        k += 1
        cells = []
        while True:
            lv, L, end = runs[k]
            if L >= 1000:
                k += 1
                break
            if end:
                raise ValueError("cut off")
            if L < 40:
                raise ValueError(f"LOW {L}")
            _, H, end = runs[k + 1]
            if end:
                raise ValueError("cut off")
            if not 40 <= H <= 999:
                raise ValueError(f"HIGH {H}")
            if 15 * H >= 4 * L and 12 * H <= 5 * L:
                v = 0
            elif 5 * H >= 3 * L and 16 * H <= 15 * L:
                v = 1
            elif 15 * H >= 16 * L and 3 * H <= 5 * L:
                v = 2
            elif 5 * H >= 12 * L and 4 * H <= 15 * L:
                v = 3
            else:
                raise ValueError(f"ratio in no class L={L} H={H}")
            cells.append(v)
            k += 2
        if len(cells) % 4 or not 8 <= len(cells) <= 68:
            raise ValueError(f"cell count {len(cells)}")
        by = [cells[q] << 6 | cells[q + 1] << 4 | cells[q + 2] << 2 | cells[q + 3]
              for q in range(0, len(cells), 4)]
        if check_byte(by[:-1]) != by[-1]:
            raise ValueError("CHECK")
        msgs.append(by[:-1])
    return msgs


def messages(rng):
    n = rng.randint(8, 16)
    out = []
    for i in range(n):
        ln = rng.choice([1, 16, rng.randint(1, 16)])
        out.append([rng.randrange(256) for _ in range(ln)])
    return out


def main():
    outdir, seed = sys.argv[1], int(sys.argv[2])
    mode = sys.argv[3] if len(sys.argv) > 3 else "random"
    rng = random.Random(seed * 7919 + hash(mode) % 1000)
    msgs = messages(rng)
    if seed == 0:
        msgs = [[18, 200], [27], [0] * 16, [255] * 16]
    jitter = 2.5 if mode != "nojit" else 0.0
    for _ in range(100):
        edges, end = build(msgs, rng, mode)
        s = sample(edges, end, rng, jitter)
        try:
            assert decode(s) == msgs
            break
        except ValueError as e:
            print("regenerate:", e, file=sys.stderr)
    else:
        sys.exit("could not make a valid signal")
    os.makedirs(outdir, exist_ok=True)
    sp = os.path.join(outdir, f"sig_{mode}_{seed}.txt")
    with open(sp, "w") as f:
        last = None
        for i, v in enumerate(s):
            if v != last:
                f.write(f"{i} {v << 16:x}\n")
                last = v
        f.write(f"{len(s)} 0\n")
    with open(os.path.join(outdir, f"msgs_{mode}_{seed}.json"), "w") as f:
        json.dump([{"msg": m, "bits": 8 * len(m)} for m in msgs], f)
    print(sp)


if __name__ == "__main__":
    main()
