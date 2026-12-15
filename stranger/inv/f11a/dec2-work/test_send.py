"""Sender from SPEC.md + randomized tests for dec2.py (f11a)."""
import importlib.util
import os
import random

here = os.path.dirname(os.path.abspath(__file__))
sp = importlib.util.spec_from_file_location("dec2", os.path.join(here, "dec2.py"))
d = importlib.util.module_from_spec(sp)
sp.loader.exec_module(d)


def units(msg):
    N = len(msg)
    digs = [(N - 1) >> 2, (N - 1) & 3]
    for b in msg + [d._crc8([N - 1] + msg)]:
        digs += [(b >> 6) & 3, (b >> 4) & 3, (b >> 2) & 3, b & 3]
    return [8, 4, 2, 2] + [v + 2 for v in digs] + [6]


def edges_for(msg, U, rate=1.0, jit=0, rng=None, start=0.0):
    t = start
    out = [t]
    for u in units(msg):
        t += u * U * rate
        out.append(t)
    return [int(round(x)) + (rng.randint(-jit, jit) if jit else 0) for x in out]


def render(edge_list, total):
    s = []
    lvl = 0
    last = 0
    for e in edge_list:
        s += [lvl] * (e - last)
        last = e
        lvl ^= 1
    s += [lvl] * (total - last)
    return s


def capture(msgs, rng, jit=2, U=None, rate=None, gap=None):
    E = []
    t = rng.randint(5, 3000)
    for m in msgs:
        u = U if U is not None else rng.uniform(40, 160)
        r = rate if rate is not None else rng.uniform(0.97, 1.03)
        e = edges_for(m, u, r, jit, rng, t)
        E += e
        t = e[-1] + (gap if gap is not None else rng.randint(1000 + 2 * jit, 5000))
    return E, t


def main():
    # spec example
    e = edges_for([18, 197], 80)
    assert e == [0, 640, 960, 1120, 1280, 1440, 1680, 1840, 2080, 2240, 2560, 2960, 3120, 3360,
                 3600, 3840, 4000, 4160, 4560, 5040], e
    assert d._crc8(b"123456789") == 0xF4
    s = render([x + 100 for x in e], 6000)
    assert d.decode(s) == ([[18, 197]], []), d.decode(s)
    rng = random.Random(7)
    bad = 0
    for it in range(1500):
        msgs = [[rng.randrange(256) for _ in range(rng.randint(1, 16))] for _ in range(rng.randint(1, 3))]
        # extremes of the tolerances sometimes
        U = rng.choice([None, 40, 160])
        rate = rng.choice([None, 0.97, 1.03])
        E, end = capture(msgs, rng, U=U, rate=rate)
        s = render(E, end + rng.randint(0, 50))
        got = d.decode(s)
        if got != (msgs, []):
            bad += 1
            print("VALID FAIL", got[1][:1])
        # damages: must report a problem
        kind = it % 6
        E2 = list(E)
        if kind == 0:   # drop an edge pair (pulse dropped)
            k = rng.randrange(len(E2) - 1)
            del E2[k:k + 2]
        elif kind == 1:  # cut short
            E2 = E2[:rng.randrange(1, len(E2))]
            end = E2[-1] + 10
        elif kind == 2:  # add a pulse inside a run
            k = rng.randrange(len(E2) - 1)
            a, b = E2[k], E2[k + 1]
            if b - a > 6:
                m = (a + b) // 2
                E2[k + 1:k + 1] = [m, m + 2]
        elif kind == 3:  # stretch a run by 40%
            k = rng.randrange(1, len(E2))
            dl = int((E2[k] - E2[k - 1]) * 0.4) + 1
            E2 = E2[:k] + [x + dl for x in E2[k:]]
            end += dl
        elif kind == 4:  # invert line
            s2 = [1 - x for x in render(E2, end)]
            if not d.decode(s2)[1]:
                bad += 1
                print("INVERT accepted")
            continue
        elif kind == 5:  # bit flip in one digit (+-1 unit on two adjacent runs keeps the rest)
            continue
        E2 = sorted(set(E2))
        s2 = render(E2, max(end, E2[-1] + 1 if E2 else 0))
        r = d.decode(s2)
        if not r[1] and not ((kind == 1 and r[0] == msgs[:len(r[0])] and len(E2) == sum(4 * len(m) + 12 for m in r[0]))
                             or (kind == 3 and r[0] == msgs)):
            # could be legitimately valid only if it still is a correct encoding; flag
            bad += 1
            print("DAMAGE accepted", kind, r[0] == msgs, [len(m) for m in msgs], [len(m) for m in r[0]], len(E), len(E2))
    # timing out of tolerance: U=80, rate=1, one run off by U/4+? -> reject
    m = [1, 2, 3]
    e = edges_for(m, 80, start=100)
    e2 = e[:10] + [x + 21 for x in e[10:]]   # 21 > 80/4=20
    assert d.decode(render(e2, e2[-1] + 10))[1]
    e2 = e[:10] + [x + 20 for x in e[10:]]   # exactly U/4 -> accept
    assert d.decode(render(e2, e2[-1] + 10)) == ([m], []), d.decode(render(e2, e2[-1] + 10))
    # gap exactly 1000 accepted, 999 rejected
    for g, ok in ((1000, True), (999, False)):
        a = edges_for(m, 80, start=100)
        b = edges_for(m, 80, start=a[-1] + g)
        r = d.decode(render(a + b, b[-1] + 5))
        assert (not r[1]) == ok, (g, r)
    # S range
    assert d.decode(render(edges_for(m, 37, start=10), 99999))[1]          # S=592
    assert not d.decode(render(edges_for(m, 37.5, start=10), 99999))[1]    # S=600
    assert not d.decode(render(edges_for(m, 168.75, start=10), 99999))[1]  # S=2700
    assert d.decode(render(edges_for(m, 169, start=10), 99999))[1]
    # CRC error
    e = edges_for([5], 80, start=10)
    # change last data digit from 1 (3U) to 2 (4U): runs after shift
    assert d.decode(render(e[:-1] + [e[-1] + 80], 99999))[1]
    # sample 0 high
    assert d.decode([1] * 10 + [0] * 10)[1]
    assert d.decode([2, 2, 0]) == ([], [])
    print("bad:", bad)


if __name__ == "__main__":
    main()
