"""Own sender + tests for f05b dec2 (written from SPEC.md)."""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dec2  # noqa: E402

T = 50


def crc(bits):
    r = 0xFF
    for j, b in enumerate(bits):
        p = 0x07 if j % 2 == 0 else 0x31
        f = ((r >> 7) & 1) ^ b
        r = (r << 1) & 0xFF
        if f:
            r ^= p
    return r


def bitsof(v, n):
    return [(v >> (n - 1 - i)) & 1 for i in range(n)]


def frame_bits(ch, words, k=None):
    k = len(words) if k is None else k
    b = bitsof(ch, 3) + bitsof(k, 3)
    for w in words:
        b += bitsof(w, 16)
    b += bitsof(crc(b), 8)
    b += [1, 1] if b.count(0) % 2 == 0 else [0, 1]
    return b


def render(frames, rate=1.0, jit=0, rng=None, lead=1000, gap=1000, tail=1000):
    """frames: list of bit lists. Returns samples."""
    ev = []          # (nominal time, wire)
    t = lead
    for fb in frames:
        for i, b in enumerate(fb):
            ev.append((t + i * T, b))
        t += (len(fb) - 1) * T + gap
    end = t - gap + tail if frames else lead + tail
    times = [round(e * rate) + (rng.randint(-2, 2) if jit else 0) for e, _ in ev]
    n = round(end * rate)
    s = [0] * n
    lvl = 0
    prev = 0
    for (et, w), tt in zip(ev, times):
        for i in range(prev, tt):
            s[i] = lvl
        lvl ^= (1 << w)
        prev = tt
    for i in range(prev, n):
        s[i] = lvl
    return s


def main():
    fails = 0

    def ok(cond, what):
        nonlocal fails
        if not cond:
            fails += 1
            print("FAIL", what)

    ok(crc([1, 0, 1, 0, 0, 0]) == 0x14, "crc ex1")
    ok(crc(bitsof(5, 3) + bitsof(1, 3) + bitsof(1, 16)) == 0xEB, "crc ex2")
    ok(frame_bits(5, []) == [1, 0, 1, 0, 0, 0, 0, 0, 0, 1, 0, 1, 0, 0, 1, 1], "ex bits")
    # spec example edges, literally
    ex = [(0, "O"), (50, "Z"), (100, "O"), (150, "Z"), (200, "Z"), (250, "Z"), (300, "Z"),
          (350, "Z"), (400, "Z"), (450, "O"), (500, "Z"), (550, "O"), (600, "Z"),
          (650, "Z"), (700, "O"), (750, "O")]
    s = [0] * (600 + 750 + 1000)
    lvl = 0
    for t, w in ex:
        lvl ^= 2 if w == "O" else 1
        for i in range(600 + t, len(s)):
            s[i] = lvl
    ok(dec2.decode(s) == ([{"ch": 5, "words": []}], []), "spec example %r" % (dec2.decode(s),))

    rng = random.Random(7)
    for it in range(2000):
        msgs = [{"ch": rng.randrange(8), "words": [rng.randrange(65536)
                                                  for _ in range(rng.randint(0, 7))]}
                for _ in range(rng.randint(0, 4))]
        fr = [frame_bits(m["ch"], m["words"]) for m in msgs]
        rate = rng.choice([0.97, 1.03, rng.uniform(0.97, 1.03)])
        s = render(fr, rate, True, rng, lead=rng.choice([600, 3000]), gap=rng.choice([1000, 3000]),
                   tail=rng.choice([600, 1000]))
        if rng.random() < 0.3:
            s = [x | 4 for x in s]          # other bits must be ignored
        got = dec2.decode(s)
        ok(got == (msgs, []), "valid %r %r" % (msgs, got[1]))
        if not msgs:
            continue
        kind = rng.choice(["cut", "drop", "add", "rate", "swap", "bitflip"])
        if kind == "cut":
            # cut within last frame or < 500 after it
            lastedge = max(i for i in range(1, len(s)) if (s[i] ^ s[i - 1]) & 3)
            firstl = lastedge - (len(fr[-1]) - 1) * 48
            c = rng.randint(max(1, firstl), lastedge + 499)
            ok(dec2.decode(s[:c])[1], "cut accepted")
        elif kind == "drop":
            ed = [i for i in range(1, len(s)) if (s[i] ^ s[i - 1]) & 3]
            i = rng.choice(ed)
            w = (s[i] ^ s[i - 1]) & 3
            # remove the edge: keep the old level until the wire's next edge
            for j in range(i, len(s)):
                s[j] ^= w
            ok(dec2.decode(s)[1], "drop accepted")
        elif kind == "add":
            ed = [i for i in range(1, len(s)) if (s[i] ^ s[i - 1]) & 3]
            i = rng.choice(ed) + rng.randint(5, 30)
            w = rng.choice([1, 2])
            for j in range(i, len(s)):
                s[j] ^= w
            ok(dec2.decode(s)[1], "add accepted")
        elif kind == "rate":
            r = rng.choice([0.75, 1.25])
            ok(dec2.decode(render(fr, r, False, rng))[1], "rate %s accepted" % r)
        elif kind == "swap":
            s2 = [((x & 1) << 1) | ((x >> 1) & 1) for x in s]
            got = dec2.decode(s2)
            # swapped wires invert every bit; essentially always invalid
            ok(got[1], "swap accepted %r" % (got,))
        elif kind == "bitflip":
            f2 = [list(f) for f in fr]
            f2[-1][rng.randrange(len(f2[-1]))] ^= 1
            ok(dec2.decode(render(f2))[1], "bitflip accepted")

    fb = frame_bits(1, [2])

    def edges_render(times_bits, end):
        s = [0] * end
        lvl = 0
        for t, b in times_bits:
            lvl ^= 1 << b
            for i in range(t, end):
                s[i] = lvl
        return s
    base = [(1000 + 50 * i, b) for i, b in enumerate(fb)]
    last = base[-1][0]
    ok(dec2.decode(edges_render(base, last + 500))[1] == [], "tail 500 ok")
    ok(dec2.decode(edges_render(base, last + 499))[1], "tail 499 bad")
    sh = [(t - 500, b) for t, b in base]
    ok(dec2.decode(edges_render(sh, last))[1] == [], "first edge at 500 ok")
    sh = [(t - 501, b) for t, b in base]
    ok(dec2.decode(edges_render(sh, last))[1], "first edge at 499 bad")
    for d, good in ((39, False), (40, True), (60, True), (61, False), (499, False)):
        b2 = [(1000 + d * i, b) for i, b in enumerate(fb)]
        ok((dec2.decode(edges_render(b2, b2[-1][0] + 600))[1] == []) == good, "interval %d" % d)
    # two frames separated by exactly 500 / 499
    f2 = frame_bits(3, [])
    for g, good in ((500, True), (499, False)):
        b2 = base + [(last + g + 50 * i, b) for i, b in enumerate(f2)]
        got = dec2.decode(edges_render(b2, b2[-1][0] + 600))
        ok((got[1] == []) == good, "gap %d %r" % (g, got))
        if good:
            ok(got[0] == [{"ch": 1, "words": [2]}, {"ch": 3, "words": []}], "two msgs")
    # simultaneous change
    s = edges_render(base, last + 600)
    s[2000] = s[2000]
    s2 = list(s)
    for i in range(last + 100, len(s2)):
        s2[i] ^= 3
    ok(dec2.decode(s2)[1], "both change")
    # wrong k (n != 16k+16), short frame
    ok(dec2.decode(edges_render([(1000 + 50 * i, 0) for i in range(4)], 2000))[1], "<6 bits")
    bad = frame_bits(1, [2], k=2)
    ok(dec2.decode(edges_render([(1000 + 50 * i, b) for i, b in enumerate(bad)], 3000))[1], "k mismatch")
    # wrong closing (closing 0,1 vs 1,1) -> also leaves Z high
    wc = fb[:-2] + ([0, 1] if fb[-2:] == [1, 1] else [1, 1])
    ok(dec2.decode(edges_render([(1000 + 50 * i, b) for i, b in enumerate(wc)], 3000))[1], "closing")
    ok(dec2.decode([3] + [0] * 1000)[1], "sample0 high")
    ok(dec2.decode([0] * 10) == ([], []), "short idle")
    print("f05b tests:", "FAILURES %d" % fails if fails else "all passed")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
