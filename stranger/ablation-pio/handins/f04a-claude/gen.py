"""Sender and an independent normative decoder (TASK.md), for my tests only.
python3 gen.py SIGNAL.txt MSGS.json   writes one small example."""
import json
import random
import sys

CL = [(43, 57), (91, 109), (139, 161), (187, 213)]


def crc(p):
    c = 0
    for b in p:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ 0x2F) & 255 if c & 128 else c << 1
    return c


def units(msg, check=None):
    r = [4, 4]
    for b in msg + [crc(msg) if check is None else check]:
        for s in (6, 4, 2, 0):
            v = b >> s & 3
            r.append(v + 1)
            if v == 3:
                r.append(1)
    r += [4, 4]
    if len(r) % 2 == 0:
        r.append(1)                        # the second closing run was low
    return r


def frame(u, rng, rate=0.0, jit=2, window=None):
    """[(level, samples)]: a spec sender, or (window) runs drawn from the class windows."""
    out, lv, t, e0 = [], 1, 0.0, 0
    for x in u:
        lo, hi = CL[x - 1]
        if window:
            n = {"lo": lo, "hi": hi, "rand": rng.randint(lo, hi), "ext": rng.choice((lo, hi))}[window]
        else:
            t += x * 50 * (1 + rate)
            e1 = round(t) + rng.choice((-jit, jit, rng.randint(-jit, jit)))
            n, e0 = e1 - e0, e1
            n = min(max(n, lo), hi)
        out.append((lv, n))
        lv ^= 1
    assert lv == 0
    return out


def runs(msgs, rng, rate=0.0, jit=2, gap=(970, 3000), window=None):
    out = [(0, rng.randint(1000, 1600))]
    for m in msgs:
        out += frame(units(m), rng, rate, jit, window) + [(0, rng.randint(*gap))]
    return out


def decode(rs):
    def c(n):
        return [k for k, (a, b) in enumerate(CL) if a <= n <= b][0]
    msgs, i = [], 1
    while i < len(rs):
        assert rs[i][0] == 1 and c(rs[i][1]) == 3 and c(rs[i + 1][1]) == 3
        i, s = i + 2, []
        while True:
            v = c(rs[i][1])
            i += 1
            if v < 3:
                s.append(v)
                continue
            v2 = c(rs[i][1])
            i += 1
            if v2 == 3:
                break
            assert v2 == 0
            s.append(3)
        if rs[i - 1][0] == 0:
            assert c(rs[i][1]) == 0
            i += 1
        assert rs[i][0] == 0 and rs[i][1] >= 600 and len(s) % 4 == 0
        i += 1
        b = [s[j] << 6 | s[j + 1] << 4 | s[j + 2] << 2 | s[j + 3] for j in range(0, len(s), 4)]
        assert 2 <= len(b) <= 17 and crc(b[:-1]) == b[-1]
        msgs.append(b[:-1])
    return msgs


def write(rs, msgs, sig, mj):
    t = 0
    with open(sig, "w") as f:
        for lv, n in rs:
            f.write(f"{t} {lv << 16:x}\n")
            t += n
        f.write(f"{t} 0\n")
    with open(mj, "w") as f:
        json.dump([{"msg": m, "bits": 8 * len(m)} for m in msgs], f)


if __name__ == "__main__":
    assert crc([0xF2]) == 0x86 and crc([1, 2, 3]) == 0x82
    rng = random.Random(1)
    msgs = [[242], [1, 2, 3], [255] * 16, [0] * 16, [rng.randrange(256) for _ in range(9)]]
    rs = runs(msgs, rng)
    assert decode(rs) == msgs
    write(rs, msgs, sys.argv[1], sys.argv[2])
