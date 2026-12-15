"""Sender for f03b (TESSERA) written from SPEC.md, plus tests of dec2.py.
    python3 stranger/f03/f03b/test_send.py
"""
import importlib.util
import os
import random

_s = importlib.util.spec_from_file_location("dec2", os.path.join(os.path.dirname(__file__), "dec2.py"))
dec = importlib.util.module_from_spec(_s)
_s.loader.exec_module(dec)

LOW = {0: 40, 1: 80, 2: 120, 3: 160}


def symbols_of(m, kx=0):
    d = [m["ch"] // 4, m["ch"] % 4]
    for v in m["vals"]:
        d += [(v >> (2 * (5 - j))) & 3 for j in range(6)]
    k = (sum((2 * i + 1) * s for i, s in enumerate(d)) + kx) % 16
    return d + [k // 4, k % 4]


def runs_of(msgs=None, rng=None, gap=1000, lead=300, tail=1000, sym_lists=None):
    runs = [(1, lead)]
    sl = sym_lists if sym_lists is not None else [symbols_of(m) for m in msgs]
    for k, syms in enumerate(sl):
        runs += [(0, 400), (1, 100)]
        for j, s in enumerate(syms):
            runs.append((0, LOW[s]))
            if j < len(syms) - 1:
                runs.append((1, 200 - LOW[s]))
        g = gap if rng is None else rng.randint(800, 1500)
        runs.append((1, g if k < len(sl) - 1 else tail))
    return runs


def render(runs, rng=None, rate=1.0, jitter=0):
    out = []
    t = 0.0
    prev = 0
    for k, (lvl, n) in enumerate(runs):
        t += n * rate
        e = round(t)
        if rng and jitter and k < len(runs) - 1:
            e += rng.randint(-jitter, jitter)
        e = max(e, prev + 1)
        out += [lvl] * (e - prev)
        prev = e
    return out


def rand_msg(rng):
    return {"ch": rng.randrange(16), "vals": [rng.randrange(4096) for _ in range(rng.randint(1, 9))]}


def main():
    fails = 0

    def check(name, cond):
        nonlocal fails
        if not cond:
            fails += 1
            print("FAIL", name)

    ex = {"ch": 5, "vals": [1234]}
    check("example syms", symbols_of(ex) == [1, 1, 1, 0, 3, 1, 0, 2, 3, 1])
    check("example", dec.decode(render(runs_of([ex]))) == ([ex], []))
    check("empty", dec.decode([]) == ([], []))
    check("idle", dec.decode([1] * 1000) == ([], []))
    check("first low", dec.decode([0] * 10 + [1] * 10)[1] != [])

    rng = random.Random(3)
    for it in range(3000):
        msgs = [rand_msg(rng) for _ in range(rng.randint(1, 4))]
        rate = rng.uniform(0.97, 1.03)
        s = render(runs_of(msgs, rng, lead=rng.randint(1, 500), tail=rng.randint(650, 900)), rng, rate, 2)
        m, p = dec.decode(s)
        if (m, p) != (msgs, []):
            check(f"valid {it} {p}", False)
            break
    # symbol low windows (keeping the period nominal, first symbol is ch digit 0 -> s=0)
    m0 = {"ch": 0, "vals": [0]}
    for n, ok in ((32, 0), (33, 1), (47, 1), (48, 0)):
        runs = runs_of([m0])
        runs[3] = (0, n)
        runs[4] = (1, 200 - n)
        check(f"low {n}", (dec.decode(render(runs))[1] == []) == bool(ok))
    # period window
    for per, ok in ((185, 0), (186, 1), (214, 1), (215, 0)):
        runs = runs_of([m0])
        runs[4] = (1, per - 40)
        check(f"period {per}", (dec.decode(render(runs))[1] == []) == bool(ok))
    for n, ok in ((371, 0), (372, 1), (428, 1), (429, 0)):
        runs = runs_of([m0])
        runs[1] = (0, n)
        check(f"start low {n}", (dec.decode(render(runs))[1] == []) == bool(ok))
    for n, ok in ((87, 0), (88, 1), (112, 1), (113, 0)):
        runs = runs_of([m0])
        runs[2] = (1, n)
        check(f"start high {n}", (dec.decode(render(runs))[1] == []) == bool(ok))
    for g, ok in ((599, 0), (600, 1)):
        runs = runs_of([m0, m0])
        idx = [k for k, r in enumerate(runs) if r == (1, 1000)][0]
        runs[idx] = (1, g)
        check(f"gap {g}", (dec.decode(render(runs))[1] == []) == bool(ok))
    check("tail 599", dec.decode(render(runs_of([m0], tail=599)))[1] != [])
    check("tail 600", dec.decode(render(runs_of([m0], tail=600)))[1] == [])
    # cut anywhere
    base = render(runs_of([ex]))
    end_frame = len(base) - 1000
    for cut in range(1, len(base)):
        p = dec.decode(base[:cut])[1]
        exp = cut <= 300 or cut >= end_frame + 600
        if (p == []) != exp:
            check(f"cut {cut} {p}", False)
            break
    check("check digits", dec.decode(render(runs_of(sym_lists=[symbols_of(ex, 1)])))[1] != [])
    m10 = {"ch": 1, "vals": list(range(10))}
    check("k=10", dec.decode(render(runs_of([m10])))[1] != [])
    m9 = {"ch": 15, "vals": [4095] * 9}
    check("k=9", dec.decode(render(runs_of([m9]))) == ([m9], []))
    check("k=0", dec.decode(render(runs_of([{"ch": 1, "vals": []}])))[1] != [])
    check("n=11", dec.decode(render(runs_of(sym_lists=[symbols_of(ex)[:-2] + [0] + symbols_of(ex)[-2:]])))[1] != [])
    # START-length low inside frame
    runs = runs_of([ex])
    runs[5] = (0, 400)
    check("start in frame", dec.decode(render(runs))[1] != [])
    for it in range(2000):
        msgs = [rand_msg(rng) for _ in range(rng.randint(1, 3))]
        runs = runs_of(msgs, rng)
        k = rng.randrange(1, len(runs) - 1)
        op = rng.randrange(4)
        if op == 0:
            runs[k:k + 2] = [(runs[k + 1][0], runs[k][1] + runs[k + 1][1])]
        elif op == 1:
            runs[k:k + 1] = [(runs[k][0], 20), (runs[k][0] ^ 1, 10), (runs[k][0], max(1, runs[k][1] - 30))]
        elif op == 2:
            runs[k] = (runs[k][0], int(runs[k][1] * 1.4))
        s = render(runs)
        if op == 3:
            s = [x ^ 1 for x in s]
        m, p = dec.decode(s)
        if p == [] and m == msgs and op != 2:
            check(f"damage {it} op {op} undetected", False)
    check("rate 1.2", dec.decode(render(runs_of([ex]), rate=1.2))[1] != [])
    check("bit1 ignored", dec.decode([x | 2 for x in render(runs_of([ex]))]) == ([ex], []))
    print("f03b tests:", "ALL OK" if not fails else f"{fails} FAILED")


if __name__ == "__main__":
    main()
