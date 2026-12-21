"""Second decoder, written from the SPEC.md steps on raw samples, fuzzed against model.py.
Also checks the numbers in SPEC.md's Example against both decoders."""
import collections
import json
import random
import re
import os
import sys
import model

CLASS = {n: k for k in range(5) for n in range(80 + 60 * k, 121 + 60 * k)}


def digits(rs):
    ks = [0] + [CLASS.get(n, -1) for n in rs]
    if -1 in ks or any(a == b for a, b in zip(ks, ks[1:])):
        return None
    return "".join(str((b - a - 1) % 5) for a, b in zip(ks, ks[1:]))


def judge(rs):
    """state, request, try, received C of an uncut ASK burst"""
    s = digits(rs) if len(rs) in (12, 16, 20, 24, 28, 32, 36) else None
    if s is None:
        return "malformed", None, None, None
    c = 1
    for ch in s[:-5]:
        c = (c * 37 + int(ch) + 1) % 1021
    C = int(s[-5:], 4)
    if c != C:
        return "bad-check", None, None, C
    if s[0] == "3":
        return "malformed", None, None, C
    body = s[3:-5]
    return "good", {"tag": int(s[1:3], 4), "data": [int(x, 4) for x in re.findall("....", body)]}, int(s[0]), C


def decode2(sig):
    """sig: bytes of 0/1 samples"""
    ex, pr = [], []
    if 0 not in sig:
        return ex, pr
    if sig[0] == 0:
        pr.append("start-low")
    # split on high stretches of 600+
    txt = sig.translate(bytes([48, 49]) + bytes(254)).decode()
    parts = [(m.start(), m.end()) for m in re.finditer("1{600,}", txt)]
    segs, pos, lead = [], 0, len(txt) - len(txt.lstrip("1"))
    first = lead
    marks = [p for p in parts if p[0] >= first]
    pos, g = first, lead
    for a, b in marks:
        segs.append((pos, a, g, False))
        pos, g = b, b - a
    if pos < len(txt):
        segs.append((pos, len(txt), g, True))
    k, V, won, open_, before, C = 0, None, False, False, None, None
    for a, b, g, cut in segs:
        r = [len(m.group()) for m in re.finditer("0+|1+", txt[a:b])]
        if cut:
            pr.append("cut")
            if len(r) == 1:
                return ex, pr
        if 465 <= r[0] <= 535 and a > 0:
            if ex:
                k = 0 if (won or k == 2) else k + 1
            won = False
            if before == "A" and g < 8000 or before == "B" and g < 2000:
                pr.append("gap-short")
            if before and k > 0 and g > 16000:
                pr.append("retry-late")
            st, q, t, C = ("malformed", None, None, None) if cut else judge(r[1:])
            if st == "malformed" and not cut:
                pr.append("malformed")
            if st == "good":
                if t != k:
                    pr.append("try-order")
                    k = t
                elif k > 0 and V is not None and V != q:
                    pr.append("repeat-differs")
                V = q
            elif k == 0:
                V = None
            ex.append({"state": st, "request": q, "try": t, "reply": None})
            open_, before = True, "A"
            continue
        before = "B"
        if not open_:
            pr.append("stray")
            continue
        open_ = False
        n0 = len(pr)
        en = ex[-1]
        en["reply"] = {"kind": "bad"}
        if en["state"] == "malformed":
            pr.append("unallowed")
            continue
        if g < 1000:
            pr.append("early")
        if g > 5000:
            pr.append("late")
        if cut:
            continue
        s = digits(r[1:])
        if 865 <= r[0] <= 935 and s == "3120":
            en["reply"] = {"kind": "no"}
            if en["state"] == "good":
                pr.append("unallowed")
        elif 665 <= r[0] <= 735 and s and len(s) == 10:
            x = C
            for ch in s[:6]:
                x = (x * 37 + int(ch) + 1) % 251
            if x != int(s[6:], 4):
                pr.append("reply-check")
                continue
            en["reply"] = {"kind": "yes", "total": int(s[:6], 4)}
            if en["state"] == "bad-check":
                pr.append("unallowed")
            elif sum(en["request"]["data"]) != int(s[:6], 4):
                pr.append("wrong-total")
            won = len(pr) == n0
        else:
            pr.append("malformed")
    if not segs[-1][3]:
        h = len(txt) - segs[-1][1]
        if before == "A" and h <= 5000:
            pr.append("cut")
        if ex and not won and k < 2 and h > 16000:
            pr.append("retry-late")
    return ex, pr


def sig_of(runs):
    return b"".join(bytes([l]) * n for l, n in runs)


def norm(runs):
    out = []
    for l, n in runs:
        if n <= 0:
            continue
        if out and out[-1][0] == l:
            out[-1][1] += n
        else:
            out.append([l, n])
    return out


def damage(rng, r):
    r = [x[:] for x in r]
    for _ in range(rng.choice([1, 1, 1, 2, 4])):
        i = rng.randrange(len(r))
        op = rng.randrange(8)
        if op == 0:
            r[i][0] ^= 1                                   # drop a pulse
        elif op == 1 and r[i][1] > 4:                      # add a pulse
            l, n = r[i]
            a = rng.randrange(1, n - 1)
            w = rng.randint(1, min(rng.choice([3, 100, 500, 900]), n - a))
            r[i:i + 1] = [[l, a], [l ^ 1, w], [l, n - a - w]]
        elif op == 2:
            r[i][1] += rng.randint(-60, 60)
        elif op == 3:
            r[i][1] = rng.choice([80, 120, 121, 599, 600, 601, 465, 535, 536, 700, 900, 999, 1000, 1999, 2000,
                                  5000, 5001, 7999, 8000, 16000, 16001])
        elif op == 4:                                      # cut short / late start
            if rng.random() < .8:
                r = r[:i + 1]
            else:
                r = r[i:]
            r[-1][1] = rng.randint(1, r[-1][1]) if r[-1][1] > 0 else 1
        elif op == 5:
            f = rng.uniform(.85, 1.15)
            r = [[l, round(n * f)] for l, n in r]
        elif op == 6:                                      # remove or duplicate a chunk
            j = min(len(r), i + 2 * rng.randint(1, 40))
            r[i:j] = [] if rng.random() < .5 else [x[:] for x in r[i:j] + r[i:j]]
        else:                                              # big gap changes
            big = [j for j, x in enumerate(r) if x[1] >= 900]
            if big:
                r[rng.choice(big)][1] = rng.choice([400, 600, 999, 1000, 5000, 5001, 7999, 8000, 16000, 16001])
        r = norm(r) or [[1, 1]]
    return r


def scripted(rng):
    """structurally clean bursts with protocol mistakes: wrong kinds, totals, tries, messages"""
    r = [[1, rng.randint(1, 3000)]]
    m, t = model.rndmsg(rng), 0

    def burst(seq, gap):
        l = 0
        for n in seq:
            r.append([l, n])
            l ^= 1
        r.append([1, gap])

    for _ in range(rng.randint(1, 8)):
        if rng.random() < .3:
            m = model.rndmsg(rng)
        t = rng.randrange(4) if rng.random() < .3 else min(t, 2)
        d = model.ask_digits(m, t)
        if rng.random() < .3:
            d[rng.randrange(len(d))] = rng.randrange(4)
        reply = rng.randrange(7)
        burst([500] + model.hops(d), rng.choice([1000, 2500, 5000, 5001, 10000, 16001] if reply < 5 else [8000, 9000, 16001]))
        C = model.und(d[-5:])
        if reply < 3:
            burst(model.yes(sum(m["data"]) + (rng.random() < .2), C + (rng.random() < .1)), rng.choice([1999, 2000, 3000, 16001]))
        elif reply < 5:
            burst(model.no(), rng.choice([2000, 3000]))
        t = 0 if reply < 3 else (t + 1) % 3
    return norm(r)


def examples():
    s = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "SPEC.md")).read().split("## Example")[1]
    for part in s.split("**Accepted at once.**")[1].split("**Retried.**"):
        end = int(re.search(r"Ends at (\d+)", part).group(1))
        wires = part[:part.index("Ends at")]
        ed = []
        for chunk in re.findall(r"(?:ASK|YES|NO|later,|3 3 0 3:)\s+((?:\d{4,5}[\s;.]*)+)", wires):
            ed += [int(x) for x in re.findall(r"\d+", chunk)]
        assert ed == sorted(ed)
        runs, p, l = [], 0, 1
        for e in ed + [end]:
            runs.append([l, e - p])
            p, l = e, l ^ 1
        want = json.loads(re.search(r"exchanges =\s*`(.*?)`", part, re.S).group(1))
        for got in (model.decode(runs), decode2(sig_of(runs))):
            assert got == (want, []), got
        print("SPEC example ok:", len(ed), "edges,", len(want), "exchanges")


if __name__ == "__main__":
    assert len(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "SPEC.md")).read().splitlines()) <= 120
    examples()
    # usage: check.py [seed] [captures]; different seeds are independent, run them in parallel
    rng = random.Random(int(sys.argv[1]) if len(sys.argv) > 1 else 7)
    seen, clean = collections.Counter(), 0
    N = int(sys.argv[2]) if len(sys.argv) > 2 else 30000
    for i in range(N):
        if i % 3 == 0:
            r = scripted(rng)
        else:
            r, exp, _ = model.session(rng, [model.rndmsg(rng) for _ in range(rng.randint(1, 3))])
        if i % 3 != 0 or rng.random() < .3:
            r = damage(rng, r)
        a, b = model.decode(r), decode2(sig_of(r))
        assert a == b, (r, a, b)
        seen.update(set(a[1]))
        clean += not a[1]
    print(N, "damaged/scripted captures agree;", clean, "clean;", dict(seen))
    # every single wrong run class: is it caught?
    miss = tot = 0
    for _ in range(300):
        m = model.rndmsg(rng)
        s = model.ask(m, 0)
        for i in range(1, len(s)):
            for n in (100, 160, 220, 280, 340):
                if n != s[i]:
                    tot += 1
                    miss += judge(s[1:i] + [n] + s[i + 1:])[0] == "good"
    print("single wrong run in an ASK accepted as good:", miss, "of", tot)
