"""Own sender for f09a (NINEPAIR) from SPEC.md, and tests of dec2.py."""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dec2  # noqa: E402

NOM = [50, 75, 100]


def frame_classes(bits, p_override=None, bad_check=False):
    n = len(bits)
    p = (-n) % 3
    padded = bits + "0" * p
    groups = [int(padded[i:i + 3], 2) for i in range(0, len(padded), 3)]
    a, b = 1, 0
    for v in groups + [p]:
        a = (a + v) % 8
        b = (b + a) % 8
    if bad_check:
        b = (b + 1) % 8
    pairs = [8] + groups + [a, b]
    cls = []
    for v in pairs:
        cls += [v // 3, v % 3]
    cls.append(p if p_override is None else p_override)
    return cls


def to_runs(classes_list, rng=None, scale=1.0, jitter=0, lead=300, gap=1000, tail=600):
    """Runs (level, length) for a capture of frames, then samples."""
    edges = []        # absolute edge times (float), levels alternate starting 1
    t = float(lead)
    for cls in classes_list:
        for c in cls:
            edges.append(t)
            t += NOM[c] * scale
        edges.append(t)
        t += gap * scale
    end = t - gap * scale + tail
    if rng and jitter:
        edges = [e + rng.uniform(-jitter, jitter) for e in edges]
    samples = []
    lvl = 0
    prev = 0
    for e in edges:
        e = int(round(e))
        samples += [lvl] * (e - prev)
        prev = e
        lvl ^= 1
    samples += [lvl] * (int(end) - prev)
    return samples


def rand_bits(rng):
    n = rng.randint(1, 120)
    return "".join(rng.choice("01") for _ in range(n))


def main():
    fails = 0

    def check(name, cond):
        nonlocal fails
        if not cond:
            fails += 1
            print("FAIL", name)

    # spec example
    cls = frame_classes("1011")
    runs = [NOM[c] for c in cls]
    check("example runs", runs == [100, 100, 75, 100, 75, 75, 75, 75, 75, 75, 100])
    m, p = dec2.decode(to_runs([cls]))
    check("example decode", m == [{"bits": "1011"}] and p == [])
    check("idle", dec2.decode([0] * 1000) == ([], []))
    check("empty", dec2.decode([]) == ([], []))

    rng = random.Random(7)
    for it in range(3000):
        msgs = [rand_bits(rng) for _ in range(rng.randint(1, 4))]
        scale = rng.uniform(0.95, 1.05)
        s = to_runs([frame_classes(b) for b in msgs], rng, scale, 2,
                    lead=rng.randint(5, 2000), gap=rng.randint(1000, 3000),
                    tail=rng.choice([5, 6, 600]))
        m, p = dec2.decode(s)
        check(f"valid {it} {p}", m == [{"bits": b} for b in msgs] and p == [])
        # gap of exactly 500 samples is accepted
    s = to_runs([frame_classes("1"), frame_classes("01")], gap=500)
    check("gap 500", dec2.decode(s) == ([{"bits": "1"}, {"bits": "01"}], []))
    s = to_runs([frame_classes("1"), frame_classes("01")], gap=499)
    check("gap 499", dec2.decode(s)[1] != [])

    # errors
    def bad(name, s):
        m, p = dec2.decode(s)
        check(name + " " + repr(m), p != [])

    bad("bad check", to_runs([frame_classes("1011", bad_check=True)]))
    # pad bit set with correct check: bits "1011"+"1" pad declared p=2 -> recompute
    g = [5, 5]
    a, b = 1, 0
    for v in g + [2]:
        a = (a + v) % 8
        b = (b + a) % 8
    cls = [2, 2] + [1, 2, 1, 2] + [a // 3, a % 3, b // 3, b % 3, 2]
    m, p = dec2.decode(to_runs([cls]))
    check("pad 1 framing", p and p[0].startswith("FRAMING"))
    cls = frame_classes("1011")
    bad("cut off", to_runs([cls], tail=0)[:-40])
    bad("starts high", [1] * 10 + to_runs([cls]))
    bad("no marker", to_runs([[1, 1] + cls[2:]]))
    bad("two runs short", to_runs([cls[:7]]))
    s = to_runs([cls])
    i = 300 + 100 + 50
    bad("timing", s[:i] + [0] * 20 + s[i:])  # stretch a 0-run to 120
    bad("too long", to_runs([frame_classes("1" * 123)]))
    m, p = dec2.decode(to_runs([frame_classes("1" * 120)]))
    check("120 bits", m == [{"bits": "1" * 120}] and p == [])
    # damaged captures don't raise
    for it in range(2000):
        msgs = [rand_bits(rng) for _ in range(3)]
        s = to_runs([frame_classes(b) for b in msgs], rng, 1.0, 2)
        k = rng.randrange(len(s))
        op = it % 4
        if op == 0:
            s = s[:k]
        elif op == 1:
            s = s[:k] + [s[k] ^ 1] * 30 + s[k:]
        elif op == 2:
            s = [x * 3 for x in s]
        else:
            s = s[::2]
        dec2.decode(s)
    print("f09a tests:", "OK" if not fails else f"{fails} FAILED")


main()
