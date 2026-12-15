"""Own sender + tests for f13a dec2 (written from SPEC.md)."""
import importlib.util
import os
import random

_s = importlib.util.spec_from_file_location("dec2", os.path.join(os.path.dirname(__file__), "dec2.py"))
d = importlib.util.module_from_spec(_s)
_s.loader.exec_module(d)


def block(v):
    d1, d2, d3, d4 = v // 125, v // 25 % 5, v // 5 % 5, v % 5
    c1 = -(d1 + d2 + d3 + d4) % 5
    c2 = -(d1 + 2 * d2 + 3 * d3 + 4 * d4) % 5
    return [d1, d2, d3, d4, c1, c2]


def frame_syms(msg):
    out = block(len(msg))
    for b in msg:
        out += block(b)
    return out


def send(msgs, rng=None, rate=1.0, jit=0, gap=500, lead=1000, tail=1000, syms_hook=None):
    """Return samples. Builds nominal edge times, scales, jitters each edge."""
    rng = rng or random.Random(0)
    t = lead
    edges = []  # (time, new level)
    for k, m in enumerate(msgs):
        syms = frame_syms(m)
        if syms_hook:
            syms = syms_hook(k, syms)
        edges.append((t, 0))
        t += 250
        lvl = 1
        for s in syms:
            edges.append((t, lvl))
            t += 40 + 30 * s
            lvl ^= 1
        edges.append((t, 1))
        t += gap if k < len(msgs) - 1 else tail
    end = t
    times = [round(e * rate) + (rng.randint(-jit, jit) if jit else 0) for e, _ in edges]
    end = round(end * rate)
    out = []
    cur = 1
    pos = 0
    for tt, (_, lv) in zip(times, edges):
        out += [cur] * (tt - pos)
        pos = tt
        cur = lv
    out += [cur] * (end - pos)
    return out


def runs_of(samples):
    from itertools import groupby
    return [(k, len(list(g))) for k, g in groupby(samples)]


def check(name, cond):
    if not cond:
        print("FAIL", name)
        raise SystemExit(1)


def main():
    rng = random.Random(42)
    # spec example
    s = send([[167]], lead=100)
    r = runs_of(s)
    check("example runs", [n for _, n in r[1:-1]] == [250, 40, 40, 40, 70, 160, 70, 70, 70, 130, 100, 130, 40])
    check("example decode", d.decode(s) == ([[167]], []))
    # correction example: third data symbol 0
    def hook(k, syms):
        syms = list(syms)
        syms[8] = 0
        return syms
    check("correction", d.decode(send([[167]], syms_hook=hook)) == ([[167]], []))
    # random valid captures, extremes of tolerance
    for it in range(3000):
        msgs = [[rng.randrange(256) for _ in range(rng.randint(1, 16))] for _ in range(rng.randint(1, 4))]
        rate = rng.choice([0.97, 1.03, rng.uniform(0.97, 1.03)])
        gap = rng.choice([400, 500, rng.randint(400, 3000)])
        hook = None
        if rng.random() < 0.3:
            def hook(k, syms, rng=rng):
                syms = list(syms)
                for b in range(0, len(syms), 6):
                    if rng.random() < 0.5:
                        p = b + rng.randrange(6)
                        syms[p] = (syms[p] + rng.randint(1, 4)) % 5
                return syms
        s = send(msgs, rng, rate=rate, jit=2, gap=gap, lead=rng.randint(5, 500), syms_hook=hook)
        got = d.decode(s)
        if got != (msgs, []):
            print(msgs, rate, gap, got)
            check("valid random", False)
    # errors
    s = send([[1, 2, 3]])
    check("cut short", d.decode(s[:len(s) - 1200])[1] != [])
    check("cut at end low", d.decode(s[:-1100])[1] != [])
    check("start low", d.decode([0] * 5 + s)[1] != [])
    check("gap short", d.decode(send([[1], [2]], gap=290))[1] != [])
    check("tail short", d.decode(send([[1]], tail=290))[1] != [])
    check("tail 300 ok", d.decode(send([[1]], tail=300)) == ([[1]], []))
    # header N=0 and N=17
    check("N=0", d.decode(send([[]]))[1] != [])
    check("N=17", d.decode(send([[0] * 17]))[1] != [])
    # value > 255
    check(">255", d.decode(send([[300]]))[1] != [])
    check("624", d.decode(send([[624]]))[1] != [])
    # stray low pulse outside frame
    s = send([[5]])
    s2 = s[:200] + [0] * 100 + s[300:]
    check("stray low", d.decode(s2)[1] != [])
    # random damage must not raise and invalid mostly
    for it in range(2000):
        msgs = [[rng.randrange(256) for _ in range(rng.randint(1, 16))] for _ in range(rng.randint(1, 3))]
        s = send(msgs, rng, jit=2)
        op = rng.randrange(4)
        if op == 0:
            p = rng.randrange(len(s)); s = s[:p]
        elif op == 1:
            p = rng.randrange(len(s)); s = s[:p] + [s[p] ^ 1] * rng.randint(1, 60) + s[p:]
        elif op == 2:
            f = rng.uniform(0.5, 1.5); s = [s[int(i / f)] for i in range(int(len(s) * f))]
        else:
            s = [x ^ 1 for x in s]
        d.decode(s)
    print("f13a tests OK")


if __name__ == "__main__":
    main()
