"""Sender for TESSERA-1 written from SPEC.md, plus tests of dec2.py."""
import importlib.util
import os
import random

_s = importlib.util.spec_from_file_location("dec2", os.path.join(os.path.dirname(__file__), "dec2.py"))
d = importlib.util.module_from_spec(_s)
_s.loader.exec_module(d)

TABLE = [("00", 1, 1), ("01", 1, 2), ("10", 2, 1), ("110", 2, 2), ("1110", 3, 1), ("1111", 3, 2)]


def crc(bits):
    reg = 0x5A5
    for b in bits:
        f = int(b) ^ (reg >> 11)
        reg = (reg << 1) & 0xFFF
        if f:
            reg ^= 0x9A7
    return reg


def frame_units(msg):
    bits = format(msg["chan"], "04b") + format(len(msg["data"]), "04b")
    bits += "".join(format(x, "08b") for x in msg["data"])
    bits += format(crc(bits), "012b")
    syms = []
    i = 0
    while i < len(bits):
        for cw, h, g in TABLE:
            chunk = bits[i:i + len(cw)]
            if len(chunk) < len(cw):
                chunk = chunk + "0"
            if chunk == cw:
                syms.append((h, g))
                i += len(cw)
                break
        else:
            raise AssertionError(bits[i:])
    units = [(1, 5), (0, 1)]
    for h, g in syms:
        units += [(1, h), (0, g)]
    units.append((1, 4))
    return units


def render(msgs, rate=1.0, jitter=2, rng=None, gaps=None, lead=1500, tail=1500):
    """Return samples. Edges at nominal * rate, each moved by +-jitter."""
    rng = rng or random.Random(0)
    levels = []  # (level, nominal samples)
    levels.append((0, lead))
    for k, m in enumerate(msgs):
        for lv, u in frame_units(m):
            levels.append((lv, 50 * u))
        levels.append((0, gaps[k] if gaps else rng.randint(1500, 3000)))
    levels[-1] = (0, tail)
    out = []
    t = 0.0
    edges = []
    for k2, (lv, n) in enumerate(levels):
        t += n if (lv == 0 and n >= 1000) else n * rate
        nxt = levels[k2 + 1][1] if k2 + 1 < len(levels) else 0
        j = 0 if (n >= 1000 or nxt >= 1000 or k2 == 0) else jitter
        if k2 == 0:
            t = n
        edges.append(round(t) + rng.randint(-j, j))
    edges[-1] = round(t)
    pos = 0
    for (lv, _), e in zip(levels, edges):
        out += [lv | (rng.randrange(4) << 1)] * (e - pos)   # junk in other bits
        pos = e
    return out


def rmsg(rng):
    return {"chan": rng.randrange(16), "data": [rng.randrange(256) for _ in range(rng.randrange(15))]}


def main():
    assert crc("") == 0x5A5 and crc("00000000") == 0x656 and crc("0011000110100101") == 0xA34
    ex = {"chan": 3, "data": [165]}
    u = frame_units(ex)
    t, edges = 0, []
    for lv, n in u:
        edges.append(("^" if lv else "v") + str(t))
        t += n
    got = " ".join(edges[1:] + ["v%d" % t])
    want = ("v5 ^6 v7 ^8 v10 ^12 v13 ^14 v16 ^18 v20 ^21 v22 ^24 v25 ^27 v29 ^30 v32 ^33 v34 "
            "^35 v37 ^39 v41 ^42 v43 ^44 v48")
    assert got == want, got
    assert d.decode(render([ex], jitter=0)) == ([ex], [])

    rng = random.Random(1)
    # valid captures
    for it in range(3000):
        msgs = [rmsg(rng) for _ in range(rng.randint(0, 4))]
        rate = rng.choice([0.97, 1.03, rng.uniform(0.97, 1.03)])
        s = render(msgs, rate, 2, rng, lead=rng.choice([1, 5, 1500]),
                   gaps=[rng.choice([1000, 1001, 1500, 3000]) for _ in msgs],
                   tail=rng.choice([1000, 1031, 5000]))
        r = d.decode(s)
        assert r == (msgs, []), (it, rate, r, msgs)
    print("valid ok")

    # damaged captures: must report a problem (or if not, decode exactly the same messages)
    stats = {}
    for it in range(4000):
        msgs = [rmsg(rng) for _ in range(rng.randint(1, 3))]
        s = render(msgs, 1.0, 2, rng)
        kind = rng.choice(["drop", "add", "stretch", "cut", "rate", "flip"])
        s = list(s)
        if kind == "drop":   # remove a high pulse: merge
            idx = [i for i in range(1, len(s)) if (s[i] & 1) != (s[i - 1] & 1)]
            a = rng.randrange(len(idx) - 1)
            lo, hi = idx[a], idx[a + 1]
            v = s[lo - 1] & 1
            for i in range(lo, hi):
                s[i] = v
        elif kind == "add":
            p = rng.randrange(len(s) - 20)
            w = rng.randint(5, 150)
            for i in range(p, min(len(s), p + w)):
                s[i] ^= 1
        elif kind == "stretch":
            idx = [i for i in range(1, len(s)) if (s[i] & 1) != (s[i - 1] & 1)]
            p = rng.choice(idx)
            s[p:p] = [s[p]] * rng.randint(15, 60)
        elif kind == "cut":
            s = s[:rng.randrange(len(s) - 999)]
        elif kind == "rate":
            f = rng.choice([0.9, 0.93, 1.07, 1.12])
            s = [s[int(i / f)] for i in range(int(len(s) * f))]
        elif kind == "flip":
            s = [x ^ 1 for x in s]
        m, p = d.decode(s)
        res = "caught" if p else ("same" if m == msgs or (kind == "cut" and m == msgs[:len(m)] and s[-1000:] == [s[-1]] * 1000 and not s[-1] & 1) else "MISSED")
        stats[(kind, res)] = stats.get((kind, res), 0) + 1
    for k in sorted(stats):
        print(k, stats[k])

    # specific edge cases
    base = render([ex], jitter=0)
    assert not d.decode(base[:-1])[1]
    assert d.decode(base[:-501])[1]
    assert d.decode([0] * 10 + [1] * 250 + [0] * 1000)[1]   # sync then cut off
    assert d.decode([0] * 999)[1] and not d.decode([0] * 1000)[1]
    two = render([ex, ex], jitter=0, gaps=[999, 0])
    assert d.decode(two)[1], d.decode(two)
    two = render([ex, ex], jitter=0, gaps=[1000, 0])
    assert d.decode(two) == ([ex, ex], [])
    # L > 14 with otherwise valid frame (build bits by hand)
    bits = "0001" + "1111" + "0" * 120
    bits += format(crc(bits), "012b")
    print("edge cases ok")


if __name__ == "__main__":
    main()
