"""Sender for SEESAW written from SPEC.md, plus tests of dec2.py."""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dec2 import decode  # noqa: E402

CELL = {0: (3, 1), 1: (4, 3), 2: (3, 4), 3: (1, 3)}


def check(data):
    c = 0xA5
    for d in data:
        c = (((c << 1) | (c >> 7)) & 0xFF) ^ d
    return c


def cells_of(data, chk=None):
    by = list(data) + [check(data) if chk is None else chk]
    out = []
    for b in by:
        out += [(b >> 6) & 3, (b >> 4) & 3, (b >> 2) & 3, b & 3]
    return out


def runs_for(msgs, rng, lead=500, gap=2500, jit=2, umin=50, umax=200, tail=2500):
    """List of (level, length)."""
    runs = [(0, lead)]
    for k, cells in enumerate(msgs):
        u = rng.randint(umin, umax)
        runs.append((1, 2 * u + rng.randint(-jit, jit)))
        for v in cells:
            u = rng.randint(umin, umax)
            a, b = CELL[v]
            runs.append((0, a * u + rng.randint(-jit, jit)))
            runs.append((1, b * u + rng.randint(-jit, jit)))
        runs.append((0, gap if k < len(msgs) - 1 else tail))
    return runs


def render(runs):
    s = []
    for lv, ln in runs:
        s += [lv] * ln
    return s


def ok(name, cond):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        global FAILS
        FAILS += 1


FAILS = 0


def main():
    rng = random.Random(7)
    assert check([18, 200]) == 0x7A and check([27]) == 0x50
    # spec example, exact timings
    ev = [(0, 0), (1, 4), (0, 10), (1, 12), (0, 20), (1, 26), (0, 32), (1, 40), (0, 42), (1, 48),
          (0, 56), (1, 62), (0, 70), (1, 76), (0, 82), (1, 84), (0, 90), (1, 92)]
    s = [0] * 100
    for k in range(0, len(ev), 2):
        t0 = ev[k][1] * 50
        t1 = ev[k + 1][1] * 50
        s += [0] * (100 + t0 - len(s)) + [1] * (t1 - t0)
    s += [0] * 1250
    r = decode(s)
    ok("spec example", r == ([[27]], []))
    # random valid
    good = 0
    for t in range(400):
        msgs = [[rng.randrange(256) for _ in range(rng.randint(1, 16))] for _ in range(rng.randint(1, 3))]
        s = render(runs_for([cells_of(m) for m in msgs], rng, lead=rng.randint(0, 3000) or 1,
                            gap=rng.randint(1250, 3000), tail=rng.randint(1000, 3000)))
        r = decode(s)
        good += r == (msgs, [])
        if r != (msgs, []) and good + 1 > t:
            print(msgs, r)
    ok("random valid 400 (%d)" % good, good == 400)
    # extremes of u
    for u in (50, 200):
        m = [list(range(16))]
        s = render(runs_for([cells_of(m[0])], rng, umin=u, umax=u))
        ok("u=%d" % u, decode(s) == (m, []))
    # empty, idle
    ok("empty", decode([]) == ([], []))
    ok("idle", decode([0] * 5000) == ([], []))
    ok("high at 0", decode([1] + [0] * 5000)[1] != [])

    def bad(name, runs):
        r = decode(render(runs))
        ok(name, r[1] != [])

    base = runs_for([cells_of([18, 200])], rng, jit=0, umin=100, umax=100)
    bad("bad check", runs_for([cells_of([18, 200], chk=0x7B)], rng))
    bad("7 cells", runs_for([cells_of([18])[:-1]], rng))
    bad("4 cells", runs_for([[0, 1, 2, 3]], rng))
    bad("cut in tail low", base[:-1] + [(0, 500)])
    bad("cut in last high", base[:-2] + [(1, 50)])
    bad("cut in header", [(0, 100), (1, 100)])
    r = list(base); r[1] = (1, 30); bad("header short", r)
    r = list(base); r[1] = (1, 1000); bad("header long", r)
    r = list(base); r[3] = (1, 1000); bad("cell high long", r)
    r = list(base); r[2] = (0, 39); r[3] = (1, 117); bad("cell low short", r)
    r = list(base); r[2] = (0, 300); r[3] = (1, 200); bad("ratio no class", r)
    # boundary ratios: value 0 boundary 15H=4L exactly
    r = list(base); v0 = cells_of([18, 200])
    print("first cell value", v0[0])
    # 17 bytes = 68 cells ok, 72 cells not
    m16 = [rng.randrange(256) for _ in range(16)]
    ok("16 bytes", decode(render(runs_for([cells_of(m16)], rng)))[0] == [m16])
    bad("17 bytes", runs_for([cells_of(m16 + [1])], rng))
    # short gap merges messages -> wrong count/check
    bad("short gap", runs_for([cells_of([1]), cells_of([2])], rng, gap=900))
    # gap exactly 1000 ok
    ok("gap 1000", decode(render(runs_for([cells_of([1]), cells_of([2])], rng, gap=1000, tail=1000)))
       == ([[1], [2]], []))
    # damage: drop / add pulses, stretch, scale, cut
    nbad = 0
    for t in range(500):
        m = [rng.randrange(256) for _ in range(rng.randint(1, 6))]
        runs = runs_for([cells_of(m)], rng)
        s = render(runs)
        kind = t % 4
        if kind == 0:   # cut short
            s = s[:rng.randrange(1, len(s) - 1200)]
        elif kind == 1:  # glitch
            p = rng.randrange(500, len(s) - 2500)
            for q in range(p, p + rng.randint(1, 30)):
                s[q] ^= 1
        elif kind == 2:  # scale rate
            f = rng.choice([0.3, 0.5, 2.0, 3.0])
            s = [s[int(k / f)] for k in range(int(len(s) * f))]
        else:  # inverted
            s = [x ^ 1 for x in s]
        r = decode(s)
        if r[1] == [] and r[0] != [m] and r[0] != []:
            nbad += 1
            print("accepted wrong", kind, m, r)
    ok("damaged never yields wrong message silently (%d)" % nbad, nbad == 0)
    print("FAILS", FAILS)


main()
