"""Make input for run_receive.py. All outputs stay beside this file."""

import json
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
LO = [43, 91, 139, 187]
HI = [57, 109, 161, 213]


def check(payload):
    c = 0
    for b in payload:
        c ^= b
        for _ in range(8):
            c = ((c << 1) & 255) ^ (0x2F if c & 128 else 0)
    return c


def frame(payload, corrupt=False):
    runs = [4, 4]
    for b in payload + [check(payload) ^ int(corrupt)]:
        for i in (6, 4, 2, 0):
            r = 1 + ((b >> i) & 3)
            runs.append(r)
            if r == 4:
                runs.append(1)
    runs.extend([4, 4])
    if len(runs) % 2 == 0:
        runs.append(1)
    return runs


def write(frames, messages, prefix="test", gap=1000, lead=1500, trail=1000):
    changes = ["0 0"]
    t = lead
    for j, lengths in enumerate(frames):
        if j:
            t += gap[j-1] if isinstance(gap, list) else gap
        for i, duration in enumerate(lengths):
            changes.append(f"{t} {0 if i % 2 else 65536:x}")
            t += duration
        if len(lengths) % 2:
            changes.append(f"{t} 0")
    changes.append(f"{t+trail} 0")
    (HERE / (prefix + ".txt")).write_text("\n".join(changes) + "\n")
    items = [dict(msg=m, bits=8*len(m)) for m in messages]
    (HERE / (prefix + ".json")).write_text(json.dumps(items))


def generate(case, seed=7):
    assert check([242]) == 0x86 and check([1, 2, 3]) == 0x82
    rng = random.Random(seed)
    msgs = [[rng.randrange(256) for _ in range(size)] for size in range(1, 17)]
    if case == "example":
        msgs = [[242], [1, 2, 3]]
    if case in ("dense", "stuff"):
        msgs = [[255 if case == "stuff" else 0]*16 for _ in range(8)]
    if case == "tiny":
        msgs = [[0] for _ in range(16)]
    if case == "short":
        msgs = [[i] for i in range(16)]
    if case == "sweep":
        msgs = [list(range(i, i + 16)) for i in range(0, 256, 16)]
    frames = []
    used = [0] * 4
    for m in msgs:
        r = frame(m)
        if case in ("lo", "dense", "short", "tiny"):
            ns = [LO[u-1] for u in r]
        elif case in ("hi", "stuff"):
            ns = [HI[u-1] for u in r]
        elif case == "sweep":
            ns = []
            for u in r:
                i = u-1
                ns.append(LO[i] + used[i] % (HI[i]-LO[i]+1))
                used[i] += 1
        elif case == "windows":
            ns = [rng.randint(LO[u-1], HI[u-1]) for u in r]
        elif case == "example":
            ns = [u*50 for u in r]
        else:
            rate = {"fast": .97, "slow": 1.03, "random": rng.uniform(.97, 1.03)}[case]
            edges = [0]
            total = 0
            for u in r:
                total += u
                edges.append(round(total * 50 * rate) + rng.randint(-2, 2))
            ns = [b-a for a, b in zip(edges, edges[1:])]
        frames.append(ns)
    gaps = [rng.randint(1000, 5000) for _ in msgs] if case == "random" else 600
    if case == "sweep":
        assert all(n >= h-l+1 for n, l, h in zip(used, LO, HI))
        gaps = [600] * 15
        gaps[7] = 66000
    write(frames, msgs, gap=gaps, trail=1)


if __name__ == "__main__":
    generate(sys.argv[1], int(sys.argv[2]) if len(sys.argv)>2 else 7)
