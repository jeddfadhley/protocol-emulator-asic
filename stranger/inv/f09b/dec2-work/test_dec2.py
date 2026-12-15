"""Own sender for f09b (TRIWALK) from SPEC.md, and tests of dec2.py."""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dec2  # noqa: E402

NOM = [40, 60, 80]


def bits_of(v, w):
    return [(v >> (w - 1 - i)) & 1 for i in range(w)]


def frame_bits(node, data, count=None, crc_xor=0):
    b = bits_of(node, 7) + bits_of(len(data) if count is None else count, 4)
    for d in data:
        b += bits_of(d, 8)
    return b + bits_of(dec2.crc(b) ^ crc_xor, 8)


def frame_lengths(bits, extra_end=False):
    """Nominal run lengths: START, bit runs, END MARK."""
    c = 0
    out = [200]
    classes = []
    for b in bits:
        c = (c + 1 + b) % 3
        classes.append(c)
        out.append(NOM[c])
    out.append(NOM[c])          # end mark repeats class
    if extra_end:
        out += [NOM[c], NOM[c]]
    return out, classes


def capture(frames, rng=None, scale=1.0, jitter=0, lead=300, gap=1000, tail=600):
    edges = []
    t = float(lead)
    for lens in frames:
        for n in lens:
            edges.append(t)
            t += n * scale
        edges.append(t)
        t += gap * scale
    end = t - gap * scale + tail
    if rng and jitter:
        edges = [e + rng.uniform(-jitter, jitter) for e in edges]
    s, lvl, prev = [], 1, 0
    for e in edges:
        e = int(round(e))
        s += [lvl] * (e - prev)
        prev = e
        lvl ^= 1
    s += [lvl] * (int(end) - prev)
    return s


def main():
    fails = 0

    def check(name, cond):
        nonlocal fails
        if not cond:
            fails += 1
            print("FAIL", name)

    check("crc example", dec2.crc(frame_bits(5, [0xA7])[:19]) == 0x30)
    check("crc empty", dec2.crc(bits_of(0, 11)) == 0xDD)
    lens, cls = frame_lengths(frame_bits(5, [167]))
    check("example classes", cls == [int(x) for x in
          "1 2 0 1 0 1 0 1 2 0 2 1 2 1 2 0 2 1 0 1 2 1 0 1 2 0 1".split()])
    check("example lens", lens[1:] == [int(x) for x in
          "60 80 40 60 40 60 40 60 80 40 80 60 80 60 80 40 80 60 40 60 80 60 40 60 80 40 60 60".split()])
    check("example decode", dec2.decode(capture([lens])) == ([{"node": 5, "data": [167]}], []))
    check("idle", dec2.decode([1] * 1000) == ([], []))

    rng = random.Random(3)
    for it in range(3000):
        msgs = [(rng.randrange(128), [rng.randrange(256) for _ in range(rng.randint(0, 14))])
                for _ in range(rng.randint(1, 4))]
        s = capture([frame_lengths(frame_bits(n, d))[0] for n, d in msgs], rng,
                    rng.uniform(0.97, 1.03), 2, lead=rng.randint(5, 2000),
                    gap=rng.randint(1000, 3000), tail=rng.choice([5, 6, 600]))
        m, p = dec2.decode(s)
        check(f"valid {it} {p}", m == [{"node": n, "data": d} for n, d in msgs] and p == [])

    def bad(name, s, kind=None):
        m, p = dec2.decode(s)
        check(name + " " + repr((m, p)), p != [] and (kind is None or p[-1].startswith(kind)))

    f = frame_lengths(frame_bits(5, [167]))[0]
    check("gap 500", dec2.decode(capture([f, f], gap=500))[1] == [])
    bad("gap 499", capture([f, f], gap=499))
    bad("crc", capture([frame_lengths(frame_bits(5, [167], crc_xor=1))[0]]), "CHECK")
    bad("count", capture([frame_lengths(frame_bits(5, [167], count=2))[0]]), "FRAMING")
    bad("count 15", capture([frame_lengths(frame_bits(5, [1] * 15))[0]]), "FRAMING")
    bad("end not last", capture([frame_lengths(frame_bits(5, [1]), extra_end=True)[0]]),
        "FRAMING")
    bad("no end", capture([f[:-2]]), "FRAMING")
    bad("start short", capture([[160] + f[1:]]), "TIMING")
    bad("cut", capture([f], tail=0)[:-10], "CUT OFF")
    bad("start low", [0] * 5 + capture([f]))
    bad("only start", capture([[200]]), "FRAMING")
    for it in range(2000):
        s = capture([frame_lengths(frame_bits(rng.randrange(128), [1, 2, 3]))[0]] * 3, rng, 1, 2)
        k = rng.randrange(len(s))
        op = it % 4
        if op == 0:
            s = s[:k]
        elif op == 1:
            s = s[:k] + [s[k] ^ 1] * 30 + s[k:]
        elif op == 2:
            s = [x * 5 for x in s]
        else:
            s = s[::2]
        dec2.decode(s)
    print("f09b tests:", "OK" if not fails else f"{fails} FAILED")


main()
