"""WEAVE-8 sender, written from TASK.md: writes OUT.txt and OUT.json for the runner.

python3 gen.py OUT SEED [--rate R] [--jit rand|ext|0] [--gap G] [--lens a,b,..]
               [--flips P] [--bad uncorr|hdr|short|long|dNN]
--flips P: with probability P per codeword (header too), flip one bit.
--bad: break the middle message (dNN: one CLK spacing of NN samples)."""
import argparse
import json
import random

ap = argparse.ArgumentParser()
ap.add_argument("out")
ap.add_argument("seed", type=int)
ap.add_argument("--rate", type=float)
ap.add_argument("--jit", default="rand")
ap.add_argument("--gap", type=int)
ap.add_argument("--lens")
ap.add_argument("--flips", type=float, default=0)
ap.add_argument("--bad")
a = ap.parse_args()
r = random.Random(a.seed)
rate = a.rate or r.uniform(.97, 1.03)


def jit():
    return {"rand": r.randint(-2, 2), "ext": r.choice((-2, 2)), "0": 0}[a.jit]


def cw(n):
    n3, n2, n1, n0 = n >> 3 & 1, n >> 2 & 1, n >> 1 & 1, n & 1
    return [n3, n2, n1, n0, n3 ^ n2 ^ n1, n3 ^ n2 ^ n0, n3 ^ n1 ^ n0, n2 ^ n1 ^ n0]


def noisy(c):
    if r.random() < a.flips:
        c[r.randrange(8)] ^= 1
    return c


assert cw(5) == [0, 1, 0, 1, 1, 0, 1, 0] and cw(12) == [1, 1, 0, 0, 0, 0, 1, 1]   # TASK.md example
lens = ([int(x) for x in a.lens.split(",")] if a.lens
        else [r.randint(1, 16) for _ in range(r.randint(8, 16))])
msgs = [[r.choice((0, 255, r.randrange(256), r.randrange(256))) for _ in range(n)] for n in lens]
ev, t, clk, dat, end = [], 1000.0, 0, 0, 0      # ev: (sample, wire, level)
for k, m in enumerate(msgs):
    bad = a.bad if k == len(msgs) // 2 else None
    W = [noisy(cw(x)) for b in m for x in (b >> 4, b & 15)]
    H = noisy(cw(len(m) - 1))
    if bad == "uncorr":
        W[1] = cw(m[0] & 15)
        W[1][1] ^= 1
        W[1][6] ^= 1
    if bad == "hdr":
        H = cw(len(m) - 1)
        H[0] ^= 1
        H[3] ^= 1
    bits = H + [w[j] for j in range(8) for w in W]
    if bad == "short":
        bits = bits[:-2]
    if bad == "long":
        bits += [0, 0]
    move = 12 + (a.seed & 1)                    # the edge moved by --bad dNN: rise or fall
    for i, b in enumerate(bits):
        if bad and bad[0] == "d" and i == move:
            t = (end + int(bad[1:])) / rate
        if b != dat:
            ev.append((round((t - 25) * rate) + jit(), 1, b))
            dat = b
        clk ^= 1
        exact = bad and bad[0] == "d" and i == move
        end = round(t * rate) + (0 if exact else jit())
        ev.append((end, 0, clk))
        t += 50
    if dat:
        ev.append((round((t - 25) * rate) + jit(), 1, 0))
        dat = 0
    t += (a.gap or r.choice((300, 300, 500, r.randint(300, 700), r.randint(300, 3000)))) - 50
ev.sort()
lev, ch = [0, 0], {0: 0}
for c, w, v in ev:
    lev[w] = v
    ch[c] = lev[0] << 16 | lev[1] << 17
with open(a.out + ".txt", "w") as f:
    for c in sorted(ch):
        f.write(f"{c} {ch[c]:06x}\n")
    f.write(f"{end + r.randint(160, 1500)} 0\n")
json.dump([{"msg": m, "bits": 8 * len(m)} for m in msgs], open(a.out + ".json", "w"))
