"""Own sender + tests for f05a dec2 (written from SPEC.md)."""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dec2  # noqa: E402

T = 40


def dibits(msg):
    out = []
    for b in msg:
        out += [(b >> 6) & 3, (b >> 4) & 3, (b >> 2) & 3, b & 3]
    return out


def check(ds):
    return sum((k + 1) * (d + 1) for k, d in enumerate(ds)) % 251


def runs_for(msgs, idle=800, lead=1000):
    """Nominal list of (level, length)."""
    r = [(1, lead)]
    for m in msgs:
        ds = dibits(m)
        c = check(ds)
        ds = ds + [(c >> 6) & 3, (c >> 4) & 3, (c >> 2) & 3, c & 3]
        r.append((0, 4 * T))
        for d in ds:
            r.append((1, (d + 1) * T))
            r.append((0, T))
        r.append((1, idle))
    return r


def render(runs, rate=1.0, jit=0, rng=None, extra_bits=0):
    # edges at absolute nominal times, scaled, each jittered
    t = 0
    edges = []
    for lv, L in runs:
        edges.append(t)
        t += L
    end = t
    pos = [round(e * rate) + (rng.randint(-jit, jit) if jit and i else 0)
           for i, e in enumerate(edges)]
    pos.append(round(end * rate))
    s = []
    for i, (lv, L) in enumerate(runs):
        n = pos[i + 1] - pos[i]
        v = lv | (extra_bits << 1 if extra_bits else 0)
        s += [v] * n
    return s


def rmsg(rng):
    return [rng.randrange(256) for _ in range(rng.randint(1, 16))]


def main():
    fails = 0

    def ok(cond, what):
        nonlocal fails
        if not cond:
            fails += 1
            print("FAIL", what)

    ok(check(dibits([0xB4])) == 21, "C B4")
    ok(check(dibits([1, 255])) == 118, "C 1,255")
    ok(check(dibits([255] * 3)) == 61, "C ff*3")
    # spec example edges
    ex = [0, 160, 280, 320, 480, 520, 600, 640, 680, 720, 760, 800, 880, 920,
          1000, 1040, 1120, 1160]
    s = [1] * 500
    lv = 0
    for a, b in zip(ex, ex[1:] + [ex[-1] + 800]):
        s += [lv] * (b - a)
        lv ^= 1
    ok(dec2.decode(s) == ([[180]], []), "spec example %r" % (dec2.decode(s),))

    rng = random.Random(5)
    for it in range(3000):
        msgs = [rmsg(rng) for _ in range(rng.randint(0, 4))]
        rate = rng.choice([0.97, 1.03, rng.uniform(0.97, 1.03)])
        s = render(runs_for(msgs, idle=rng.choice([800, 2000]), lead=rng.choice([800, 3000])),
                   rate, 2, rng, extra_bits=rng.randrange(4))
        got = dec2.decode(s)
        ok(got == (msgs, []), "valid %r %r" % (msgs, got[1]))
        if not msgs:
            continue
        # damage: must be invalid (or, for benign, valid)
        kind = rng.choice(["cut", "drop", "add", "stretch", "rate", "flip", "lowfirst"])
        d = list(s)
        if kind == "cut":
            # cut inside the last frame (before its idle gap gets >= 400)
            last = len(d) - 1
            while d[last] & 1:
                last -= 1
            fs = last
            while not (d[fs - 1] & 1 and all(d[j] & 1 for j in range(max(0, fs - 400), fs))):
                fs -= 1
                while d[fs] & 1:
                    fs -= 1
                while fs > 0 and not d[fs - 1] & 1:
                    fs -= 1
            c = rng.randint(fs + 1, last + 1)
            d = d[:c]
            # valid only if it ends with >=400 high after a frame end: never here
            got = dec2.decode(d)
            ok(got[1], "cut %d accepted" % c)
        elif kind == "drop":
            # remove one low pulse (fill high)
            lows = [i for i in range(1, len(d)) if not d[i] & 1 and d[i - 1] & 1]
            i = rng.choice(lows)
            while i < len(d) and not d[i] & 1:
                d[i] |= 1
                i += 1
            ok(dec2.decode(d)[1], "drop accepted")
        elif kind == "add":
            highs = [i for i in range(1, len(d)) if d[i] & 1]
            i = rng.choice(highs[1100:]) if len(highs) > 1100 else highs[-1]
            for j in range(i, min(len(d), i + 40)):
                d[j] &= ~1
            got = dec2.decode(d)
            # adding a pulse could in principle form something valid; just ensure no raise
        elif kind == "stretch":
            got = dec2.decode(render(runs_for(msgs), 1.12))
            ok(got[1], "rate 1.12 accepted")
        elif kind == "rate":
            got = dec2.decode(render(runs_for(msgs), 0.85))
            ok(got[1], "rate 0.85 accepted")
        elif kind == "flip":
            d = [x ^ 1 for x in d]
            ok(dec2.decode(d)[1], "inverted accepted")
        elif kind == "lowfirst":
            ok(dec2.decode([0] * 10 + d)[1], "low first accepted")

    # specific error cases
    base = runs_for([[1, 2]])

    def mod(idx, L):
        r = list(base)
        r[idx] = (r[idx][0], L)
        return render(r)
    ok(dec2.decode(mod(0, 399))[1], "first 399")
    ok(not dec2.decode(mod(0, 400))[1], "first 400")
    ok(dec2.decode(mod(1, 143))[1] and dec2.decode(mod(1, 177))[1], "start bounds")
    ok(not dec2.decode(mod(1, 144))[1] and not dec2.decode(mod(1, 176))[1], "start ok bounds")
    ok(dec2.decode(mod(3, 29))[1] and dec2.decode(mod(3, 51))[1], "close bounds")
    ok(not dec2.decode(mod(3, 30))[1] and not dec2.decode(mod(3, 50))[1], "close ok")
    ok(dec2.decode(mod(len(base) - 1, 399))[1], "final idle 399 (cut)")
    ok(dec2.decode(mod(len(base) - 1, 400)) == ([[1, 2]], []), "final idle 400")
    for L in (51, 67, 93, 105, 135, 143, 177, 399, 29):
        r = list(base)
        r[2] = (1, L)
        ok(dec2.decode(render(r))[1], "high %d" % L)
    # m = 0 and m = 4, m not multiple of 4
    ok(dec2.decode(render([(1, 1000), (0, 160), (1, 800)]))[1], "m=0")
    r = [(1, 1000), (0, 160)] + [(1, 40), (0, 40)] * 4 + [(1, 800)]
    ok(dec2.decode(render(r))[1], "m=4")
    # m=68 ok, m=72 bad
    ok(dec2.decode(render(runs_for([[7] * 16])))[0] == [[7] * 16], "16 bytes")
    r = runs_for([[7] * 16])
    r = r[:2] + [(1, 40), (0, 40)] * 4 + r[2:]
    ok(dec2.decode(render(r))[1], "m=72")
    # wrong check
    r = list(base)
    r[-3] = (1, 40 if r[-3][1] != 40 else 80)
    ok(dec2.decode(render(r))[1], "bad check")
    ok(dec2.decode([1] * 100) == ([], []), "short all high")
    ok(dec2.decode([1] * 1000 + [0] * 5)[1], "ends low")
    print("f05a tests:", "FAILURES %d" % fails if fails else "all passed")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
