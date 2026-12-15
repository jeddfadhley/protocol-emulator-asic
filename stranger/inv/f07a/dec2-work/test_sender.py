"""Own sender + tests for f07a (TRITOGGLE), written from SPEC.md."""
import importlib.util
import os
import random

_s = importlib.util.spec_from_file_location("dec2a", os.path.join(os.path.dirname(__file__), "dec2.py"))
dec = importlib.util.module_from_spec(_s)
_s.loader.exec_module(dec)


def trits_for(msg):
    by = list(msg) + [dec._crc8(msg)]
    bits = []
    for b in by:
        bits += [(b >> (7 - i)) & 1 for i in range(8)]
    while len(bits) % 3:
        bits.append(0)
    tr = []
    for i in range(0, len(bits), 3):
        v = 4 * bits[i] + 2 * bits[i + 1] + bits[i + 2]
        tr += [v // 3, v % 3]
    return tr + [2, 2]


def event_list(msgs, rng, scale=1.0, spacing=None, gap=None):
    """[(time, mask)] for all frames, plus total length."""
    evs = []
    t = 10 + rng.randrange(500)
    lev = 0
    for fi, msg in enumerate(msgs):
        tr = trits_for(msg)
        for k in tr:
            m = {0: 1, 1: 2, 2: 3}[k]
            evs.append((t, m))
            lev ^= m
            t += round((spacing if spacing else rng.uniform(60, 150)) * scale)
        if lev:
            evs.append((t, lev))
            lev = 0
            t += round((spacing if spacing else rng.uniform(60, 150)) * scale)
        last = evs[-1][0]
        t = last + round((gap if gap else rng.uniform(1000, 2000)) * scale)
    return evs, evs[-1][0] + 3 + rng.randrange(300)


def render(evs, n, rng, jitter=2):
    toggles = []
    for t, m in evs:
        for w in (0, 1):
            if m >> w & 1:
                toggles.append((t + rng.randint(-jitter, jitter), w))
    toggles.sort()
    s = [0] * n
    lev = 0
    pos = 0
    for t, w in toggles:
        for i in range(pos, t):
            s[i] = lev
        pos = max(pos, t)
        lev ^= 1 << w
    for i in range(pos, n):
        s[i] = lev
    return s


def rand_msg(rng):
    return [rng.randrange(256) for _ in range(rng.randint(1, 16))]


def main():
    assert dec._crc8([0x2B]) == 0x6C and dec._crc8([0x31, 0x32, 0x33]) == 0x66
    # spec example
    tr = trits_for([43])
    assert tr == [0, 1, 0, 2, 2, 0, 2, 0, 2, 0, 0, 0, 2, 2], tr
    rng = random.Random(0)
    evs, n = event_list([[43]], rng, spacing=75)
    s = render(evs, n + 5, rng, jitter=0)
    assert [chr(80 + 0) for _ in ()] == []
    assert dec.decode(s) == ([[43]], []), dec.decode(s)
    # random valid captures at tolerance extremes
    for it in range(1500):
        msgs = [rand_msg(rng) for _ in range(rng.randint(1, 4))]
        scale = rng.choice([0.95, 1.05, rng.uniform(0.95, 1.05)])
        sp = rng.choice([None, 60, 150])
        gp = rng.choice([None, 1000])
        evs, n = event_list(msgs, rng, scale, sp, gp)
        s = render(evs, n, rng)
        r = dec.decode(s)
        assert r == (msgs, []), (it, msgs, r)
        # extra bits in other positions are ignored
        s2 = [x | (rng.randrange(4) << 2) for x in s]
        assert dec.decode(s2) == (msgs, [])
    # errors
    def bad(s, code):
        m, p = dec.decode(s)
        assert p and any(x.startswith(f"error {code}") for x in p), (code, p)
        return m
    rng = random.Random(5)
    evs, n = event_list([[1, 2, 3]], rng, spacing=75)
    s = render(evs, n, rng, 0)
    assert dec.decode(s) == ([[1, 2, 3]], [])
    bad([1] + s, 1)
    bad(s + [2], 1)
    # error 2: shift an event 21..39 skewed B
    ev2 = list(evs)
    i = [k for k, e in enumerate(ev2) if e[1] == 3][0]
    t0 = ev2[i][0]
    ev2[i:i + 1] = [(t0, 1), (t0 + 30, 2)]
    assert bad(render(ev2, n, rng, 0), 2) == []
    # error 3: two frames 300 apart
    e1, n1 = event_list([[5, 6]], rng, spacing=75)
    e2 = [(t + e1[-1][0] + 300 - e1[0][0], m) for t, m in e1]
    m = bad(render(e1 + e2, e2[-1][0] + 10, rng, 0), 3)
    # error 4: cut short
    assert bad(s[:evs[10][0] + 5], 4) == []
    # error 5: missing homing (frame for [43] has homing B)
    e5, n5 = event_list([[43]], rng, spacing=75)
    assert bad(render(e5[:-1], n5, rng, 0), 5) == []
    # error 5: wrong homing kind - replace B homing by P,Q separated
    # error 6: m<2 -> zero message bytes: pairs for [C] only
    def frame_from_trits(tr):
        lev = 0
        ev = []
        t = 5
        for k in tr:
            mm = {0: 1, 1: 2, 2: 3}[k]
            ev.append((t, mm)); lev ^= mm; t += 75
        if lev:
            ev.append((t, lev))
        return render(ev, t + 100, rng, 0)
    bad(frame_from_trits([0, 0, 0, 0, 0, 0, 2, 2]), 6)   # 9 bits: m=1
    # r>2: 7 pairs = 21 bits -> m=2 r=5
    bad(frame_from_trits([0, 0] * 7 + [2, 2]), 6)
    # error 7: 6 pairs = 18 bits, m=2, r=2 with last bit 1: msg [0], crc 0 -> last group 001
    bad(frame_from_trits([0, 0] * 5 + [0, 1] + [2, 2]), 7)
    # valid by trits: [0], C=0 : 18 bits all zero
    assert dec.decode(frame_from_trits([0, 0] * 6 + [2, 2])) == ([[0]], [])
    # error 8
    bad(frame_from_trits([0, 1] + [0, 0] * 5 + [2, 2]), 8)
    print("f07a tests OK")


if __name__ == "__main__":
    main()
