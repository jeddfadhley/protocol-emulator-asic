"""Sender for NOTCH written from SPEC.md, plus tests of dec2.py."""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dec2 import decode  # noqa: E402

FAILS = 0


def ok(name, cond):
    global FAILS
    print(("ok   " if cond else "FAIL ") + name)
    FAILS += not cond


def symbols(addr, data, chk=None, n=None):
    n = len(data) if n is None else n
    sy = [(addr >> 2) & 3, addr & 3, (n >> 2) & 3, n & 3]
    for b in data:
        sy += [(b >> 6) & 3, (b >> 4) & 3, (b >> 2) & 3, b & 3]
    x = 0
    for v in sy:
        x = (7 * x + v + 1) & 0xFF
    c = x if chk is None else chk
    return sy + [(c >> 6) & 3, (c >> 4) & 3, (c >> 2) & 3, c & 3]


def send(msgs, rng, lead=300, gap=2500, tail=1500, tmin=250, tmax=1000, jit=2, mark_off=0.0):
    """msgs: list of symbol lists (None = header-only/no-mark slot). Returns
    FRAME edge list and MARK edge list (sample indices)."""
    t = lead
    fe, me = [], []
    for k, sy in enumerate(msgs):
        fe.append(t)
        t += rng.randint(tmin, tmax)            # header slot
        for v in sy:
            T = rng.randint(tmin, tmax)
            fe.append(t)
            pos = t + round((v + 1) * T / 5 + mark_off * T) + rng.randint(-jit, jit)
            me.append(pos)
            t += T
        fe.append(t)
        t += gap if k < len(msgs) - 1 else tail
    return fe, me, t


def render(fe, me, n):
    s = [0] * n
    for edges, bit in ((fe, 1), (me, 2)):
        edges = sorted(edges)
        lv = 0
        prev = 0
        for e in edges + [n]:
            if lv:
                for q in range(prev, min(e, n)):
                    s[q] |= bit
            lv ^= 1
            prev = e
    return s


def main():
    rng = random.Random(11)
    # spec example
    fe = [k * 500 + 100 for k in range(14)]
    me = [x * 50 + 100 for x in (14, 24, 32, 44, 52, 64, 76, 88, 94, 102, 116, 128)]
    ok("spec symbols", symbols(5, [27]) == [1, 1, 0, 1, 0, 1, 2, 3, 1, 0, 2, 3])
    ok("spec example", decode(render(fe, me, 100 + 130 * 50 + 1600)) == ([{"addr": 5, "data": [27]}], []))
    good = 0
    for t in range(400):
        msgs = [{"addr": rng.randrange(16), "data": [rng.randrange(256) for _ in range(rng.randint(0, 15))]}
                for _ in range(rng.randint(1, 3))]
        fe, me, n = send([symbols(m["addr"], m["data"]) for m in msgs], rng,
                         lead=rng.randint(1, 2000), gap=rng.randint(1600, 3000),
                         tail=rng.randint(1200, 2000), mark_off=rng.uniform(-0.05, 0.05))
        r = decode(render(fe, me, n))
        good += r == (msgs, [])
        if r != (msgs, []):
            print(msgs, r)
    ok("random valid 400 (%d)" % good, good == 400)
    for T in (250, 1000):
        m = {"addr": 15, "data": list(range(0, 255, 17))}
        fe, me, n = send([symbols(15, m["data"])], rng, tmin=T, tmax=T)
        ok("T=%d" % T, decode(render(fe, me, n)) == ([m], []))
    ok("empty", decode([]) == ([], []))
    ok("idle", decode([0] * 3000) == ([], []))
    ok("MARK high at 0", decode([2] + [0] * 3000)[1] != [])

    def bad(name, fe, me, n):
        r = decode(render(fe, me, n))
        ok(name, r[1] != [] and (r[0] == [] or 'outside' in r[1][0]))

    sy = symbols(5, [27])
    bad("bad check", *send([symbols(5, [27], chk=76)], rng))
    bad("N mismatch", *send([symbols(5, [27], n=2)], rng))
    bad("7 data slots", *send([sy[:7]], rng))
    fe, me, n = send([sy], rng)
    bad("cut off", fe, me, fe[-1] - 5)
    bad("cut in low slot", fe, me, fe[-2] + 100)
    bad("extra mark in header", fe, me + [fe[0] + 100], n)
    bad("mark in gap", fe, me + [n - 300, n - 200], n)
    bad("mark before message", fe, me + [50, 100], n)
    bad("2 marks in slot", fe, me + [fe[3] + 30, fe[3] + 60], n)
    bad("missing mark", fe, me[:4] + me[5:] + [n - 100], n)
    bad("mark no window", *send([sy], rng, mark_off=0.07, jit=0))
    fe2 = list(fe); fe2[3] = fe2[2] + 230; bad("slot short", fe2, me, n)
    fe3 = [x + (600 if k >= 1 else 0) for k, x in enumerate(fe)]
    me3 = [x + 600 for x in me]
    bad("header long", fe3, me3, n + 600)
    bad("short gap", *send([sy, sy], rng, gap=1000))
    fe, me, n = send([sy, sy], rng, gap=1041, tail=1041)
    ok("gap 1041", decode(render(fe, me, n)) == ([{"addr": 5, "data": [27]}] * 2, []))
    # damage
    nbad = 0
    for t in range(500):
        m = {"addr": rng.randrange(16), "data": [rng.randrange(256) for _ in range(rng.randint(0, 5))]}
        fe, me, n = send([symbols(m["addr"], m["data"])], rng)
        s = render(fe, me, n)
        kind = t % 4
        if kind == 0:
            s = s[:rng.randrange(1, n - 1)]
        elif kind == 1:
            p = rng.randrange(300, n - 1500)
            b = rng.choice([1, 2])
            for q in range(p, p + rng.randint(1, 40)):
                s[q] ^= b
        elif kind == 2:
            f = rng.choice([0.2, 0.4, 2.5, 4.0])
            s = [s[int(k / f)] for k in range(int(len(s) * f))]
        else:
            s = [((x & 1) << 1) | (x >> 1) for x in s]
        r = decode(s)
        if r[1] == [] and r[0] not in ([m], []):
            nbad += 1
            print("accepted wrong", kind, m, r)
    ok("damaged never yields wrong message silently (%d)" % nbad, nbad == 0)
    print("FAILS", FAILS)


main()
