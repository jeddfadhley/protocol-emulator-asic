"""Sender from SPEC.md + randomized tests for dec2.py (f11b)."""
import importlib.util
import os
import random

here = os.path.dirname(os.path.abspath(__file__))
sp = importlib.util.spec_from_file_location("dec2", os.path.join(here, "dec2.py"))
d = importlib.util.module_from_spec(sp)
sp.loader.exec_module(d)


def cells(data, pad_one=False):
    N = len(data)
    bits = [(N >> (3 - k)) & 1 for k in range(4)]
    for b in data + [d._crc8([N] + data)]:
        bits += [(b >> (7 - k)) & 1 for k in range(8)]
    K = -(-(12 + 8 * N) // 3)
    K += K % 2
    bits += [0] * (3 * K - len(bits))
    if pad_one and len(bits) > 12 + 8 * N:
        bits[-1] = 1
    return [bits[3 * c] * 4 + bits[3 * c + 1] * 2 + bits[3 * c + 2] for c in range(K)]


def edges_for(data, U, rate=1.0, jit=0, rng=None, start=0.0, pad_one=False):
    """[(time, wire)] in time order."""
    ev = [(0, 0), (4, 1), (8, 0), (12, 1)]
    for c, v in enumerate(cells(data, pad_one)):
        t = 18 + 6 * c
        w = v >> 2
        ev += [(t, w), (t + (v & 3) + 1, 1 - w)]
    out = []
    for t, w in ev:
        x = int(round(start + t * U * rate)) + (rng.randint(-2, 2) if jit else 0)
        out.append((x, w))
    return out


def render(ev, total):
    ev = sorted(ev)
    s = []
    lvl = 3
    last = 0
    for t, w in ev:
        if t > last:
            s += [lvl] * (t - last)
            last = t
        lvl ^= 1 << w
    s += [lvl] * (total - last)
    return s


def main():
    assert d._crc8(b"123456789") == 0xF7
    assert cells([167]) == [0, 6, 4, 7, 0, 7, 4, 0]
    e = edges_for([167], 100)
    assert [t for t, _ in e] == [0, 400, 800, 1200, 1800, 1900, 2400, 2700, 3000, 3100, 3600, 4000,
                                 4200, 4300, 4800, 5200, 5400, 5500, 6000, 6100]
    assert "".join("AB"[w] for _, w in e) == "ABABABBABABAABBABAAB"
    assert d.decode(render(edges_for([167], 100, start=50), 7000)) == ([{"data": [167]}], [])
    assert d.decode(render(edges_for([], 100, start=50), 7000)) == ([{"data": []}], [])
    rng = random.Random(3)
    bad = 0
    for it in range(1500):
        msgs = [[rng.randrange(256) for _ in range(rng.randint(0, 15))] for _ in range(rng.randint(1, 3))]
        ev = []
        t = rng.randint(5, 3000)
        for m in msgs:
            U = rng.choice([50, 150, rng.uniform(50, 150)])
            r = rng.choice([0.97, 1.03, rng.uniform(0.97, 1.03)])
            e = edges_for(m, U, r, True, rng, t)
            ev += e
            t = max(x for x, _ in e) + rng.randint(1004, 4000)
        s = render(ev, t)
        got = d.decode(s)
        want = [{"data": m} for m in msgs]
        if got != (want, []):
            bad += 1
            print("VALID FAIL", got[1][:1])
        kind = it % 5
        ev2 = sorted(ev)
        if kind == 0:
            k = rng.randrange(len(ev2))
            del ev2[k]
        elif kind == 1:   # cut short (not at boundary: check below)
            ev2 = ev2[:rng.randrange(1, len(ev2))]
        elif kind == 2:   # swap wires
            ev2 = [(x, 1 - w) for x, w in ev2]
        elif kind == 3:   # extra toggle pair on one wire
            k = rng.randrange(len(ev2) - 1)
            x = ev2[k][0] + 3
            ev2 += [(x, 0), (x + 3, 0)]
        elif kind == 4:   # padding one / stretch
            if any(len(m) % 3 != 0 for m in msgs[:1]) and (12 + 8 * len(msgs[0])) % 6:
                ev2 = edges_for(msgs[0], 100, start=10, pad_one=True)
            else:
                continue
        r = d.decode(render(ev2, (max(x for x, _ in ev2) + 10) if ev2 else 10))
        if not r[1]:
            if kind == 1 and len(ev2) == sum(4 + 2 * len(cells(m)) for m in msgs[:len(r[0])]):
                continue
            bad += 1
            print("DAMAGE accepted", kind)
    m = [1, 2]
    # lag exactly U/4 off: accepted; one more: rejected (U=100, S=1200, U/4=25)
    for off, ok in ((25, True), (26, False)):
        e = edges_for(m, 100, start=10)
        e[5] = (e[5][0] + off, e[5][1])
        r = d.decode(render(e, 99999))
        assert (not r[1]) == ok, (off, r)
    # gap 1000 ok, 999 not
    for g, ok in ((1000, True), (999, False)):
        a = edges_for(m, 100, start=10)
        b = edges_for(m, 100, start=a[-1][0] + g)
        r = d.decode(render(a + b, 99999))
        assert (not r[1]) == ok, (g, r)
    # S range
    assert d.decode(render(edges_for(m, 47, start=10), 99999))[1]          # S=564
    assert not d.decode(render(edges_for(m, 47.5, start=10), 99999))[1]    # S=570
    assert not d.decode(render(edges_for(m, 1870 / 12, start=10), 99999))[1]
    assert d.decode(render(edges_for(m, 157, start=10), 99999))[1]          # 1884
    assert d.decode([0, 3, 3])[1]
    assert d.decode([7, 3, 3]) == ([], [])
    print("bad:", bad)


if __name__ == "__main__":
    main()
