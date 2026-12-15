"""Sender for OTQ-4 written from SPEC.md, plus tests of dec2.py."""
import importlib.util
import os
import random

_s = importlib.util.spec_from_file_location("dec2", os.path.join(os.path.dirname(__file__), "dec2.py"))
dec = importlib.util.module_from_spec(_s)
_s.loader.exec_module(dec)


def check(data):
    c = 0
    for v in data:
        c = (c * 11 + v + 1) % 509
    return c


def masks_for(words):
    digits = []
    for w in words:
        digits += [(w >> 9) & 7, (w >> 6) & 7, (w >> 3) & 7, w & 7]
    c = check(digits)
    digits += [c // 64, (c // 8) % 8, c % 8]
    ms = []
    x = 0
    for v in digits:
        p = 0 if bin(v).count("1") % 2 else 8
        m = v | p
        ms.append(m)
        x ^= m
    ms.append(x)
    return ms


def send(msgs, rng, rate=1.0, jit=2, start=None, tail=None, gap=None):
    """Return samples. Per-edge times: nominal * rate + jitter (+-jit)."""
    edges = []  # (time, wire)
    t = start if start is not None else rng.randrange(0, 500)
    for mi, words in enumerate(msgs):
        if mi:
            t += (gap if gap is not None else rng.randrange(300, 801)) * rate
        for j, m in enumerate(masks_for(words)):
            if j:
                t += 50 * rate
            base = t
            for k in range(4):
                if m >> k & 1:
                    edges.append((base + rng.uniform(-jit, jit), k))
    if not edges:
        return [0] * 1000
    # convert to sample indices (>=1)
    ev = sorted((max(1, int(round(e))), k) for e, k in edges)
    end = ev[-1][0] + (tail if tail is not None else rng.randrange(260, 600))
    out = [0] * end
    lvl = 0
    pos = 0
    for idx, k in ev:
        for i in range(pos, min(idx, end)):
            out[i] = lvl
        pos = min(idx, end)
        lvl ^= 1 << k
    for i in range(pos, end):
        out[i] = lvl
    return out


def rnd_msgs(rng):
    return [[rng.randrange(4096) for _ in range(rng.randrange(1, 11))]
            for _ in range(rng.randrange(1, 5))]


def main():
    rng = random.Random(7)
    # example from spec
    assert masks_for([1234, 7]) == [0b0010, 0b1011, 0b0010, 0b0010, 0b1000, 0b1000, 0b1000,
                                    0b0111, 0b0111, 0b0010, 0b1101, 0b1110]
    s = send([[1234, 7]], rng, jit=0, start=1200, tail=300)
    assert dec.decode(s) == ([[1234, 7]], []), dec.decode(s)
    assert dec.decode([0] * 5000) == ([], [])
    n_ok = 0
    for it in range(3000):
        msgs = rnd_msgs(rng)
        rate = rng.uniform(0.95, 1.05)
        s = send(msgs, rng, rate=rate, jit=2)
        if rng.random() < 0.3:
            s = [x | (rng.randrange(16) << 4) for x in s]   # ignored upper bits
        m, p = dec.decode(s)
        assert (m, p) == (msgs, []), (msgs, m, p, rate)
        n_ok += 1
    print("valid ok", n_ok)

    # broken / damaged: must report problems
    bad = 0
    kinds = {}
    for it in range(4000):
        msgs = rnd_msgs(rng)
        s = send(msgs, rng, rate=rng.uniform(0.95, 1.05), jit=2)
        kind = rng.choice(["drop", "add", "cut", "stretch", "rate", "swap", "invert0"])
        s2 = list(s)
        ch = [i for i in range(1, len(s)) if s[i] != s[i - 1]]
        if kind == "drop":   # remove one toggle on one wire: wire stays toggled
            i = rng.choice(ch)
            k = (s[i] ^ s[i - 1]).bit_length() - 1
            j = i
            while j < len(s2) and ((s[j] >> k) & 1) == ((s[i] >> k) & 1):
                s2[j] ^= 1 << k
                j += 1
        elif kind == "add":  # add a short pulse on a random wire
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
            f = rng.choice([0.8, 0.85, 0.88, 1.12, 1.2])
            s2 = [s[min(len(s) - 1, int(i / f))] for i in range(int(len(s) * f))]
        elif kind == "swap":
            a, b = rng.sample(range(4), 2)
            s2 = []
            for x in s:
                y = x & ~((1 << a) | (1 << b))
                y |= ((x >> a) & 1) << b | ((x >> b) & 1) << a
                s2.append(y)
        elif kind == "invert0":
            s2 = [x ^ 1 for x in s]
        m, p = dec.decode(s2)
        if s2 != s and not p and m == msgs:
            pass  # damage did not change meaning (possible for e.g. cut in tail? no)
        if not p:
            kinds.setdefault(kind, []).append((msgs, m))
        else:
            bad += 1
    for k, v in kinds.items():
        print("undetected", k, len(v), v[:2])
    print("damaged detected", bad)


if __name__ == "__main__":
    main()
