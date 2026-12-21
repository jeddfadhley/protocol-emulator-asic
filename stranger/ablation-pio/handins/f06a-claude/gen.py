"""Test sender for TALLY, from TASK.md, and a reference decoder.
python3 gen.py SEED MODE OUTBASE   (also imported by selftest.py)"""
import bisect
import json
import random
import sys


def check(b):
    c = 0x5A
    for x in b:
        c = ((c << 1 | c >> 7) & 255) ^ x
    return c


def symbols(msg, chk=None, pad=0):
    B = list(msg) + [check(msg) if chk is None else chk]
    bits = "".join(f"{x:08b}" for x in B)
    n = -len(bits) % 3
    bits += f"{pad:0{n}b}" if n else ""
    return [int(bits[i:i + 3], 2) for i in range(0, len(bits), 3)]


def bursts(msg, **k):
    return [(5, 1)] + [((v >> 1) + 1, v & 1) for v in symbols(msg, **k)] + [(5, 0)]


def signal(groups, rng, rate=1.0, jit=2, gap=(1000, 3000), hook=None, dat="nom"):
    """groups: lists of (pulses, d). Returns ([(clock, value)], length).
    jit: 0-2 = random; "+"/"-" = every CLK rise 2 late and fall 2 early, or
    the other way. hook(group, burst, pulse, "h"|"l", dur) may change a
    nominal duration. dat "free": DAT edges anywhere the spec allows."""
    ev, d0, t = [], 0, 700.0

    def J():
        return rng.randint(-2, 2) if isinstance(jit, str) else rng.randint(-jit, jit)

    def edge(x, rise):
        if isinstance(jit, str):
            return round(x) + (2 if rise == (jit == "+") else -2)
        return round(x) + J()
    for gi, g in enumerate(groups):
        for bi, (n, d) in enumerate(g):
            if d != d0:
                off = 100 * rate if dat == "nom" else rng.uniform(25, 168 if bi else 600)
                ev.append((round(t - off) + (J() if dat == "nom" else 0), 1, d))
                d0 = d
            for p in range(n):
                h = 50
                lo = 50 if p < n - 1 else 200 if bi < len(g) - 1 else rng.randint(*gap)
                if hook:
                    h = hook(gi, bi, p, "h", h)
                    lo = hook(gi, bi, p, "l", lo)
                ev.append((edge(t, True), 0, 1))
                t += h * rate
                ev.append((edge(t, False), 0, 0))
                t += lo * rate
        if d0:
            ev.append((round(t - 300), 1, 0))
            d0 = 0
    ev.sort()
    v, out = 0, [(0, 0)]
    for c, b, x in ev:
        v = v & ~(1 << b) | x << b
        if out[-1][0] == c:
            out[-1] = (c, v)
        else:
            out.append((c, v))
    return out, round(t)


def expand(ch, n):
    s = []
    for i, (c, v) in enumerate(ch):
        s += [v] * ((ch[i + 1][0] if i + 1 < len(ch) else n) - c)
    return s


def decode(s):
    """TASK.md's rules on samples -> (messages, errors)."""
    err = []
    if s[0] & 3 or s[-1] & 3:
        err.append(("idle",))
    E = [i for i in range(1, len(s)) if (s[i] ^ s[i - 1]) & 1]
    D = [i for i in range(1, len(s)) if (s[i] ^ s[i - 1]) & 2]
    groups = []
    for k in range(0, len(E) - 1, 2):
        r, f = E[k], E[k + 1]
        low = r - E[k - 1] if k else 10**9
        if not 40 <= f - r <= 60:
            err.append(("high", r, f - r))
        if low >= 600:
            groups.append([[1, s[r] >> 1 & 1]])
        elif 160 <= low <= 240:
            groups[-1].append([1, s[r] >> 1 & 1])
        else:
            if not 40 <= low <= 60:
                err.append(("low", r, low))
            groups[-1][-1][0] += 1
    for x in D:
        i = bisect.bisect_right(E, x)
        a = E[i - 1] if i else None
        b = E[i] if i < len(E) else None
        if (s[x] & 1 or (a is not None and (x - a < 20 or b is not None and b - a <= 60))
                or (b is not None and b - x < 20)):
            err.append(("dat", x))
    msgs = []
    for g in groups:
        if len(g) < 2 or g[0] != [5, 1] or g[-1] != [5, 0] or any(n > 4 for n, _ in g[1:-1]):
            err.append(("frame", g))
            continue
        bits = "".join(f"{2 * (n - 1) + d:03b}" for n, d in g[1:-1])
        K = len(bits) // 8
        by = [int(bits[8 * i:8 * i + 8], 2) for i in range(K)]
        if (not 2 <= K <= 16 or len(bits) - 8 * K > 2 or "1" in bits[8 * K:]
                or check(by[:-1]) != by[-1]):
            err.append(("check", g))
            continue
        msgs.append(by[:-1])
    return msgs, err


def rand_msgs(rng, n=None):
    def byte():
        return rng.choice([rng.randrange(256), rng.randrange(256), rng.randrange(256), 0, 255, 0x5A])
    return [[byte() for _ in range(rng.choice([1, 2, 3, 15, rng.randint(1, 15), rng.randint(1, 15)]))]
            for _ in range(n or rng.randint(8, 16))]


def write(base, ch, n, msgs):
    with open(base + ".txt", "w") as f:
        for c, v in ch:
            f.write(f"{c} {v << 16:x}\n")
        f.write(f"{n} 0\n")
    with open(base + ".json", "w") as f:
        json.dump([{"msg": m, "bits": 8 * len(m)} for m in msgs], f)


MODES = {"nom": dict(),
         "fast": dict(rate=.97), "slow": dict(rate=1.03),
         "fast+": dict(rate=.97, jit="+", dat="free"), "fast-": dict(rate=.97, jit="-", dat="free"),
         "slow+": dict(rate=1.03, jit="+", dat="free"), "slow-": dict(rate=1.03, jit="-", dat="free"),
         "fastmin": dict(rate=.97, gap=(1000, 1000), dat="free"),
         "longgap": dict(rate=1.03, gap=(1000, 30000), dat="free"),
         # the receiver's windows, not the sender's: 38+4=42..., 20 % off
         "win-": dict(rate=.88, jit="+", gap=(1150, 1500)),
         "win+": dict(rate=1.12, jit="-", gap=(1000, 1500))}


def make(seed, mode, msgs=None):
    rng = random.Random(seed)
    msgs = msgs or rand_msgs(rng)
    ch, n = signal([bursts(m) for m in msgs], rng, **MODES[mode])
    got, err = decode(expand(ch, n))
    assert got == msgs and not err, err[:5]
    return ch, n, msgs


if __name__ == "__main__":
    write(sys.argv[3], *make(int(sys.argv[1]), sys.argv[2]))
