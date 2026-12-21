"""Signal generator and checks for the TALLY receiver, written from TASK.md.

    python3 stranger/f06a/check.py              every check, on the model
    python3 stranger/f06a/check.py write DIR    SIGNAL/MSGS files for run_receive.py

Each signal is also decoded by ref(), a plain decoder of the spec that works
on the samples' edges, so the generator and the spec are compared as well.
"""
import asyncio
import json
import multiprocessing as mp
import os
import random
import sys

D = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(D, "..", "..", "sw"), os.path.join(D, "..", "kit")]
import rxcommon                                      # noqa: E402
from run_receive import SlowBench                    # noqa: E402


def bursts(msg, check_xor=0, extra=(), pad=0):
    c, bits = 0x5A, ""
    for b in msg:
        c = ((c << 1 | c >> 7) & 0xFF) ^ b
        bits += f"{b:08b}"
    bits += f"{c ^ check_xor:08b}"
    n = -len(bits) % 3
    bits += f"{pad:0{n}b}" if n else ""
    s = [int(bits[i:i + 3], 2) for i in range(0, len(bits), 3)] + list(extra)
    return [(5, 1)] + [((v >> 1) + 1, v & 1) for v in s] + [(5, 0)]


def build(groups, rng, rate=1.0, jit=2, gap=(1000, 3000), exact=None, dat="nominal", lead=None):
    """groups: lists of (n, d). Returns edges {"c": [...], "d": [...]}, length.
    exact = (high, low, burst gap) lengths instead of rate and jitter."""
    j = (lambda: rng.randint(-jit, jit)) if jit else (lambda: 0)
    H, L, G = exact or (50 * rate, 50 * rate, 200 * rate)
    t, ce, de, lvl = float(lead or rng.randint(1000, 3000)), [], [], 0
    prev_fall = None
    for g in groups:
        for i, (n, d) in enumerate(g):
            rise = round(t) + j()
            if d != lvl:
                a = prev_fall if prev_fall is not None else 0
                if dat == "nominal":
                    x = round(t - 100 * rate) + j()
                elif dat == "early":
                    x = a + 20
                elif dat == "late":
                    x = rise - 20
                else:
                    x = rng.randint(a + 20, rise - 20)
                de.append(x)
                lvl = d
            for p in range(n):
                r = rise if p == 0 else round(t) + j()
                f = round(t + H) + j()
                ce += [r, f]
                t += H + L
            t += G - L
            prev_fall = ce[-1]
        t += -G + max(rng.randint(*gap) * rate, 600)
    if lvl:
        de.append(prev_fall + 200)
    return ce, de, max(ce[-1:] + de[-1:] + [0]) + rng.choice([1, 700, 2500])


def ref(ce, de, n):
    """The spec: messages by group, None for a bad one. (Error 1 is not used.)"""
    clk = lambda x: sum(1 for e in ce if e <= x) & 1          # noqa: E731
    dlev = lambda x: sum(1 for e in de if e <= x) & 1         # noqa: E731
    groups, cur, bad = [], [], False
    for i in range(0, len(ce), 2):
        r, f = ce[i], ce[i + 1]
        low = None if i == 0 else r - ce[i - 1]
        if low is None or low >= 600:
            if cur:
                groups.append((cur, bad))
            cur, bad = [[1, dlev(r)]], False
        elif 40 <= low <= 60:
            cur[-1][0] += 1
        else:
            bad |= not 160 <= low <= 240
            cur.append([1, dlev(r)])
        bad |= not 40 <= f - r <= 60
        for x in de:
            lo = ce[i - 1] if i else None
            if r <= x < f or (lo is None or lo <= x) and x < r and (
                    lo is not None and (40 <= r - lo <= 60 or x - lo < 20) or r - x < 20):
                bad = True
            if f <= x < f + 20:
                bad = True
    groups.append((cur, bad))
    out = []
    for g, bad in groups:
        g = [tuple(b) for b in g]
        ok = not bad and len(g) > 1 and g[0] == (5, 1) and g[-1] == (5, 0) and all(b[0] < 5 for b in g[1:-1])
        if ok:
            bits = "".join(f"{2 * (a - 1) + b:03b}" for a, b in g[1:-1])
            K = len(bits) // 8
            by = [int(bits[8 * q:8 * q + 8], 2) for q in range(K)]
            c = 0x5A
            for b in by[:-1]:
                c = ((c << 1 | c >> 7) & 0xFF) ^ b
            ok = 2 <= K <= 16 and len(g) - 2 == -(-8 * K // 3) and "1" not in bits[8 * K:] and by[-1] == c
        out.append(by[:-1] if ok else None)
    return out


def samples(ce, de, n):
    ev, s, c, d, last = sorted([(e, 1) for e in ce] + [(e, 2) for e in de]), [], 0, 0, 0
    for e, w in ev:
        s += [(c | d << 1) << 16] * (e - last)
        c, d, last = c ^ (w == 1), d ^ (w == 2), e
    return s + [(c | d << 1) << 16] * (n - last)


def play(job):
    name, sig, slow, count = job
    want = [m for m in ref(*sig) if m is not None]
    A = rxcommon.load(os.path.join(D, "handin.py"), "handin")
    w = sum(len(m) + 4 for m in want)
    k = len(want) if count is None else count
    got, rep = asyncio.run(rxcommon.run(SlowBench(slow), samples(*sig), 3 << 16, A, k,
                                        4 * w + 64, w + 16, 0))
    if name in ("bad: one burst", "bad: no end"):    # NOTES.md: the next message is lost too
        want = want[:1]
    ok = got == want and (count is not None or not rep["problems"])
    return name, ok, rep["reads"], rep["read_limit"], len(want), sig[2], rep["problems"], (got, want) if not ok else None


def msg(rng, n=None):
    n = n or rng.randint(1, 15)
    return [rng.choice([0, 255, rng.randint(0, 255), rng.randint(0, 255)]) for _ in range(n)]


def jobs():
    out = []

    def add(name, groups, rng, slow=0, truth=None, **kw):
        sig = build(groups, rng, **kw)
        if truth is not None:
            assert ref(*sig) == truth, name
        out.append((name, sig, slow, None))
    R = random.Random
    for slow in (0, 220):                   # long gaps against the read limit
        r = R(7)
        ms = [msg(r) for _ in range(8)]
        add(f"long gaps/{slow}", [bursts(m) for m in ms], r, slow, ms, gap=(1000, 100000))
    for s in range(48):                     # the judge's kind of test
        r = R(s)
        ms = [msg(r) for _ in range(r.randint(8, 16))]
        add(f"random{s}", [bursts(m) for m in ms], r, slow=(0, 220)[s & 1], truth=ms,
            rate=(0.97, 1.03, r.uniform(.97, 1.03))[s % 3], jit=2,
            gap=((1000, 1000), (1000, 3000), (1000, 20000), (1000, 25000))[s // 3 % 4],
            dat=("nominal", "early", "late", "any")[s // 2 % 4])
    for i, m in enumerate(([0] * 15, [255] * 15, [0], [255], None)):    # rates of data
        for slow in (0, 220):
            r = R(i)
            ms = [m or msg(r, q % 15 + 1) for q in range(16)]
            add(f"data{i}/{slow}", [bursts(x) for x in ms], r, slow, ms, rate=.97, gap=(1000, 1000))
    for h in (40, 60):                      # the exact windows, all at once
        for lo in (40, 60):
            for g in (160, 240):
                for b in (600 + (h == 40), 1000):     # see NOTES.md: 600 then 40
                    r = R(h * lo + g + b)
                    ms = [msg(r, q) for q in (1, 2, 3, 4, 8, 15)]
                    add(f"exact{h}/{lo}/{g}/{b}", [bursts(x) for x in ms], r, 220, ms, jit=0,
                        exact=(h, lo, g), gap=(b, b), dat=r.choice(("early", "late")))
    # one fault in the middle message of three
    r = R(99)
    ms = [[12, 200], msg(r, 4), [1, 2, 3]]

    def bad(name, sig, n_ok=2):
        assert sum(m is not None for m in ref(*sig)) == n_ok, name
        out.append((name, sig, 0, n_ok))
    for nm, g in (("check", bursts(ms[1], check_xor=1)), ("check80", bursts(ms[1], check_xor=128)),
                  ("pad1", bursts([5], pad=1)), ("pad2", bursts([5], pad=2)),
                  ("pad3", bursts([5, 6, 7], pad=1)),
                  ("extra symbol", bursts(ms[1], extra=[0])), ("missing", bursts([5, 6])[:-2] + [(5, 0)]),
                  ("16 bytes", bursts(msg(r, 16))), ("0 bytes", bursts([])), ("markers only", [(5, 1), (5, 0)]),
                  ("one burst", [(5, 1)]), ("no start", bursts(ms[1])[1:]), ("no end", bursts(ms[1])[:-1]),
                  ("start d0", [(5, 0)] + bursts(ms[1])[1:]), ("end d1", bursts(ms[1])[:-1] + [(5, 1)]),
                  ("6 pulses", bursts(ms[1])[:4] + [(6, 0)] + bursts(ms[1])[4:]),
                  ("6 start", [(6, 1)] + bursts(ms[1])[1:]), ("6 end", bursts(ms[1])[:-1] + [(6, 0)]),
                  ("4 start", [(4, 1)] + bursts(ms[1])[1:]),
                  ("marker inside", bursts(ms[1])[:4] + [(5, 0)] + bursts(ms[1])[4:]),
                  ("start inside", bursts(ms[1])[:4] + [(5, 1)] + bursts(ms[1])[4:])):
        bad("bad: " + nm, build([bursts(ms[0]), g, bursts(ms[2])], R(5), gap=(1500, 1500)))
    base = build([bursts(m) for m in ms], R(1), jit=0, gap=(1500, 1500))
    starts = [i for i in range(2, len(base[0]), 2) if base[0][i] - base[0][i - 1] >= 600]

    def stretch(i, length):                 # the run that ends at edge i gets this length
        ce, de, n = base
        dx = length - (ce[i] - ce[i - 1])
        cut = ce[i] - 45 if length >= 100 else ce[i]
        return [e + dx if q >= i else e for q, e in enumerate(ce)], [e + dx if e >= cut else e for e in de], n + dx
    lo, hi = starts
    for i in range(lo, hi):
        run = base[0][i + 1] - base[0][i]
        if i + 1 == hi or r.random() < .5 and i > lo + 12:
            continue
        for ln in ((39, 40, 60, 61) if run == 50 else (150, 159, 160, 240, 241, 300)):
            s = stretch(i + 1, ln)
            v = sum(m is not None for m in ref(*s))
            out.append((f"edge{i - lo + 1} run {ln}", s, 0, v))
    for ln, v in ((599, 1), (600, 3), (601, 3), (241, 1), (200, 1), (50, 1)):
        s = stretch(lo, ln)
        s = (s[0], sorted(s[1]), s[2])
        got = ref(*s)
        out.append((f"boundary {ln}", s, 0, sum(m is not None for m in got)))
    ce, de, n = base                        # DAT edges at the limits, and extra ones
    for x0 in [e for e in de if ce[lo] < e < ce[hi - 1]][:6]:
        a = max(e for e in ce if e <= x0)
        b = min(e for e in ce if e > x0)
        for x in (a - 1, a, a + 1, a + 10, a + 18, a + 19, a + 20, a + 21, b - 21, b - 20, b - 19, b - 18, b - 5, b - 1, b, b + 1, b + 20):
            s = (ce, sorted(x if e == x0 else e for e in de), n)
            out.append((f"DAT edge a{x - a:+} b{x - b:+}", s, 0, sum(m is not None for m in ref(*s))))
    for q in range(lo, lo + 24):            # a pulse of DAT inside a high or a low
        mid = (ce[q] + ce[q + 1]) // 2
        s = (ce, sorted(de + [mid - 4, mid + 4]), n)
        out.append((f"DAT pulse in run {q - lo}", s, 0, sum(m is not None for m in ref(*s))))
    return out


def main():
    J = jobs()
    if sys.argv[1:2] == ["write"]:
        for name, (ce, de, n), _, c in J:
            if c is None:
                p = os.path.join(sys.argv[2], name.replace("/", "_"))
                s, out, last = samples(ce, de, n), [], None
                for i, v in enumerate(s):
                    if v != last:
                        out.append(f"{i} {v:x}")
                        last = v
                open(p + ".txt", "w").write("\n".join(out + [f"{n} 0"]) + "\n")
                json.dump([{"msg": m, "bits": 8 * len(m)} for m in ref(ce, de, n)], open(p + ".json", "w"))
        return
    fails = 0
    with mp.Pool() as pool:
        for name, ok, rd, lim, k, n, prob, diff in pool.imap(play, J):
            fails += not ok
            if not ok or not name.startswith(("edge", "DAT", "bad")):
                print(f"{'ok  ' if ok else 'FAIL'} {name}: {k} messages, {n} clocks, reads {rd}/{lim}", prob or "", diff or "")
    print(f"{len(J)} signals, {fails} failed")


if __name__ == "__main__":
    main()
