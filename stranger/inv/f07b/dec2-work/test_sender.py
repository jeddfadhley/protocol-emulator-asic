"""Own sender + tests for f07b (SEESAW), written from SPEC.md."""
import importlib.util
import os
import random

_s = importlib.util.spec_from_file_location("dec2b", os.path.join(os.path.dirname(__file__), "dec2.py"))
dec = importlib.util.module_from_spec(_s)
_s.loader.exec_module(dec)


def digits_for(tag, data):
    c = dec._crc8([tag] + list(data))
    d = [tag >> 2, tag & 3]
    for b in list(data) + [c]:
        d += [(b >> 6) & 3, (b >> 4) & 3, (b >> 2) & 3, b & 3]
    return d


def burst_list(digits, lev):
    """[(wire, count)] including end bursts; lev = [A, B] updated."""
    out = []
    w = 0
    for dg in digits:
        out.append((w, dg + 1))
        lev[w] ^= (dg + 1) & 1
        w ^= 1
    for _ in range(2):
        c = 5 if lev[w] else 6
        out.append((w, c))
        lev[w] = 0
        w ^= 1
    return out


def edges_for(frames_bursts, rng, scale=1.0, spacing=None, gap=None):
    """[(t, wire)] nominal times."""
    ed = []
    t = 10 + rng.randrange(500)
    for bl in frames_bursts:
        for w, c in bl:
            for _ in range(c):
                ed.append((t, w))
                t += round((spacing if spacing else 50) * scale)
        t = ed[-1][0] + round((gap if gap else rng.uniform(1000, 2500)) * scale)
    return ed, ed[-1][0] + 3 + rng.randrange(300)


def render(ed, n, rng, jitter=2):
    tog = sorted((t + rng.randint(-jitter, jitter), w) for t, w in ed)
    s = [0] * n
    lev = 0
    pos = 0
    for t, w in tog:
        for i in range(pos, t):
            s[i] = lev
        pos = max(pos, t)
        lev ^= 1 << w
    for i in range(pos, n):
        s[i] = lev
    return s


def main():
    assert dec._crc8([0x09]) == 0x31 and dec._crc8([0x31, 0x32, 0x33]) == 0x9D
    assert digits_for(9, []) == [2, 1, 0, 3, 0, 1]
    bl = burst_list(digits_for(9, []), [0, 0])
    assert bl == [(0, 3), (1, 2), (0, 1), (1, 4), (0, 1), (1, 2), (0, 5), (1, 6)], bl
    rng = random.Random(0)
    ed, n = edges_for([bl], rng)
    s = render(ed, n, rng, 0)
    assert dec.decode(s) == ([{"tag": 9, "data": []}], [])
    for it in range(1500):
        msgs = [{"tag": rng.randrange(16), "data": [rng.randrange(256) for _ in range(rng.randint(0, 14))]}
                for _ in range(rng.randint(1, 4))]
        lev = [0, 0]
        fb = [burst_list(digits_for(m["tag"], m["data"]), lev) for m in msgs]
        scale = rng.choice([0.97, 1.03, rng.uniform(0.97, 1.03)])
        ed, n = edges_for(fb, rng, scale, None, rng.choice([None, 1000]))
        s = render(ed, n, rng)
        r = dec.decode(s)
        assert r == (msgs, []), (it, msgs, r)
        assert dec.decode([x | (rng.randrange(4) << 2) for x in s]) == (msgs, [])

    def bad(s, code):
        m, p = dec.decode(s)
        assert p and any(x.startswith(f"error {code}") for x in p), (code, p)
        return m

    def cap(bursts_frames, sp=50, gap=1500):
        ed, n = edges_for(bursts_frames, rng, 1.0, sp, gap)
        return render(ed, n, rng, 0)

    good = burst_list(digits_for(3, [7, 8]), [0, 0])
    assert dec.decode(cap([good])) == ([{"tag": 3, "data": [7, 8]}], [])
    s = cap([good])
    bad([3] + s, 1)
    bad(s + [1], 1)
    bad(cap([good], sp=25), 2)
    # same-sample change on both wires
    s2 = list(s)
    i = next(k for k in range(1, len(s2)) if s2[k] != s2[k - 1])
    for k in range(i, len(s2)):
        s2[k] ^= 2
    bad(s2 + [0], 2)
    m = bad(cap([good, good], gap=300), 3)
    bad(cap([[(1, 2)] + good]), 4)
    bad(s[:len(s) // 2], 5)
    bad(cap([good[:-1]]), 6)
    bad(cap([good + [(0, 1)]]), 6)
    bad(cap([good[:-2] + [(good[-2][0], 7), good[-1]]]), 6)
    # D=10: drop a byte's digits
    d = digits_for(3, [7])[:-2]
    bad(cap([burst_list(d, [0, 0])]), 7)
    d = digits_for(3, [7])
    d[-1] ^= 1
    bad(cap([burst_list(d, [0, 0])]), 8)
    print("f07b tests OK")


if __name__ == "__main__":
    main()
