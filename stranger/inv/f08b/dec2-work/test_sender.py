"""Sender for SWL-4 written from SPEC.md, plus tests of dec2.py."""
import importlib.util
import os
import random

_s = importlib.util.spec_from_file_location("dec2", os.path.join(os.path.dirname(__file__), "dec2.py"))
dec = importlib.util.module_from_spec(_s)
_s.loader.exec_module(dec)


def check(data):
    c = 0xA5
    for b in data:
        c = ((c << 1) | (c >> 7)) & 0xFF
        c ^= b
    return c


def nibbles(data):
    out = []
    for b in data + [check(data)]:
        out += [b >> 4, b & 15]
    return out


def send(msgs, rng, rate=1.0, jit=2, start=None, tail=None, gap=None, wide=None):
    """Edges as (time, wire, level). STB = wire 0, D0..D2 = wires 1..3."""
    edges = []
    t = start if start is not None else rng.randrange(31, 500)   # time of first rise
    J = lambda: rng.uniform(-jit, jit)
    dl = 0
    for mi, data in enumerate(msgs):
        if mi:
            t = f + (gap if gap is not None else rng.randrange(300, 801)) * rate
        for j, nb in enumerate(nibbles(data)):
            if j:
                t = f + 60 * rate
            # data change 30 before rise
            want = nb & 7
            for k in range(3):
                if (want ^ dl) >> k & 1:
                    edges.append((t - 30 * rate + J(), k + 1, (want >> k) & 1))
            dl = want
            w = 80 if nb & 8 else 40
            edges.append((t + J(), 0, 1))
            f = t + w * rate
            edges.append((f + J(), 0, 0))
        for k in range(3):
            if dl >> k & 1:
                edges.append((f + 30 * rate + J(), k + 1, 0))
        dl = 0
    if not edges:
        return [0] * 1000
    ev = sorted((max(1, int(round(e))), k, v) for e, k, v in edges)
    end = ev[-1][0] + (tail if tail is not None else rng.randrange(290, 600))
    out = [0] * end
    lvl = 0
    pos = 0
    for idx, k, v in ev:
        for i in range(pos, idx):
            out[i] = lvl
        pos = idx
        lvl = (lvl & ~(1 << k)) | (v << k)
    for i in range(pos, end):
        out[i] = lvl
    return out


def rnd_msgs(rng):
    return [[rng.randrange(256) for _ in range(rng.randrange(1, 17))]
            for _ in range(rng.randrange(1, 5))]


def main():
    rng = random.Random(9)
    assert check([0x3C, 0xA7]) == 0x49
    assert nibbles([60, 167]) == [3, 12, 10, 7, 4, 9]
    s = send([[60, 167]], rng, jit=0, start=1230, tail=300)
    assert s[1199] == 0 and s[1200] == 0b0110 and s[1230] == 0b0111 and s[1270] == 0b0110
    assert s[1919] == 0b0010 and s[1920] == 0
    assert dec.decode(s) == ([[60, 167]], []), dec.decode(s)
    assert dec.decode([0] * 5000) == ([], [])
    for it in range(3000):
        msgs = rnd_msgs(rng)
        rate = rng.uniform(0.95, 1.05)
        s = send(msgs, rng, rate=rate, jit=2)
        if rng.random() < 0.3:
            s = [x | (rng.randrange(16) << 4) for x in s]
        m, p = dec.decode(s)
        assert (m, p) == (msgs, []), (msgs, m, p, rate)
    print("valid ok 3000")

    kinds = {}
    det = 0
    for it in range(4000):
        msgs = rnd_msgs(rng)
        s = send(msgs, rng, rate=rng.uniform(0.95, 1.05), jit=2)
        kind = rng.choice(["drop", "add", "cut", "stretch", "rate", "swap"])
        s2 = list(s)
        ch = [i for i in range(1, len(s)) if s[i] != s[i - 1]]
        if kind == "drop":
            i = rng.choice(ch)
            k = (s[i] ^ s[i - 1]).bit_length() - 1
            j = i
            while j < len(s2) and ((s[j] >> k) & 1) == ((s[i] >> k) & 1):
                s2[j] ^= 1 << k
                j += 1
        elif kind == "add":
            k = rng.randrange(4)
            i = rng.randrange(1, len(s) - 30)
            for j in range(i, i + rng.randrange(1, 30)):
                s2[j] ^= 1 << k
        elif kind == "cut":
            s2 = s[:rng.randrange(1, len(s) - 1)]
        elif kind == "stretch":
            i = rng.choice(ch)
            s2 = s[:i] + [s[i - 1]] * rng.randrange(9, 200) + s[i:]
        elif kind == "rate":
            fct = rng.choice([0.8, 0.85, 0.88, 1.12, 1.2])
            s2 = [s[min(len(s) - 1, int(i / fct))] for i in range(int(len(s) * fct))]
        elif kind == "swap":
            a, b = rng.sample(range(4), 2)
            s2 = []
            for x in s:
                y = x & ~((1 << a) | (1 << b))
                y |= ((x >> a) & 1) << b | ((x >> b) & 1) << a
                s2.append(y)
        m, p = dec.decode(s2)
        if not p:
            kinds.setdefault(kind, []).append((msgs, m))
        else:
            det += 1
    for k, v in kinds.items():
        print("undetected", k, len(v), v[:2])
    print("damaged detected", det)


if __name__ == "__main__":
    main()
