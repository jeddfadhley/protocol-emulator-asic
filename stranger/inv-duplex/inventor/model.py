"""TALLYHOP reference: codec, session simulator, strict decoder (stdlib only)."""
import random

K = 37


def dg(v, n):
    return [(v >> (2 * i)) & 3 for i in range(n - 1, -1, -1)]


def und(ds):
    v = 0
    for d in ds:
        v = v * 4 + d
    return v


def fold(c, ds, m):
    for d in ds:
        c = (c * K + d + 1) % m
    return c


def hops(ds):
    k, o = 0, []
    for d in ds:
        k = (k + d + 1) % 5
        o.append(100 + 60 * k)
    return o


def ask_digits(req, t):
    b = [t] + dg(req["tag"], 2) + [x for v in req["data"] for x in dg(v, 4)]
    return b + dg(fold(1, b, 1021), 5)


def yes_digits(total, C):
    b = dg(total, 6)
    return b + dg(fold(C, b, 251), 4)


NO = [3, 1, 2, 0]


def ask(req, t):
    return [500] + hops(ask_digits(req, t))


def yes(total, C):
    return [700] + hops(yes_digits(total, C))


def no():
    return [900] + hops(NO)


def unhop(runs):
    k, o = 0, []
    for n in runs:
        c = (n + 20 - 100) // 60
        if not 0 <= c <= 4 or abs(n - 100 - 60 * c) > 20 or c == k:
            return None
        o.append((c - k) % 5 - 1)
        k = c
    return o


def decode(runs):
    """runs = [[level, length], ...] covering the capture"""
    P, X, bursts = [], [], []
    g = cur = None
    endhigh, lowend = 0, False
    if runs and runs[0][0] == 0:
        P.append("start-low")
    for i, (l, n) in enumerate(runs):
        last = i == len(runs) - 1
        if l == 0:
            if cur is None:
                cur = []
            cur.append(n)
            if last:
                bursts.append((g, cur, True))
                lowend = True
        elif cur is None:
            g = None
        elif n >= 600:
            bursts.append((g, cur, False))
            cur, g, endhigh = None, n, n
        elif last:
            bursts.append((g, cur, True))
        else:
            cur.append(n)
    k, V, won, prev, op, C = 0, None, False, None, False, None

    def nxt():
        return 0 if won or k == 2 else k + 1

    for bi, (g, r, cut) in enumerate(bursts):
        if cut:
            P.append("cut")
            if lowend and len(r) == 1:
                return X, P
        startlow = bi == 0 and runs[0][0] == 0
        if abs(r[0] - 500) <= 35 and not startlow:
            if X:
                k = nxt()
            won = False
            if prev:
                if g < (8000 if prev == "ask" else 2000):
                    P.append("gap-short")
                if k and g > 16000:
                    P.append("retry-late")
            prev, op, C = "ask", True, None
            d = None
            if not cut and len(r) - 1 in range(12, 37, 4):
                d = unhop(r[1:])
            st, q, t = "malformed", None, None
            if d:
                C = und(d[-5:])
                if fold(1, d[:-5], 1021) != C:
                    st = "bad-check"
                elif d[0] < 3:
                    st, t, b = "good", d[0], d[3:-5]
                    q = {"tag": und(d[1:3]),
                         "data": [und(b[i:i + 4]) for i in range(0, len(b), 4)]}
            if st == "malformed" and not cut:
                P.append("malformed")
            if st == "good":
                if t != k:
                    P.append("try-order")
                    k = t
                elif k and V is not None and V != q:
                    P.append("repeat-differs")
                V = q
            elif k == 0:
                V = None
            X.append({"state": st, "request": q, "try": t, "reply": None})
            continue
        prev = "reply"
        if not op:
            P.append("stray")
            continue
        op, e, p0 = False, X[-1], len(P)
        e["reply"] = {"kind": "bad"}
        if e["state"] == "malformed":
            P.append("unallowed")
            continue
        if g < 1000:
            P.append("early")
        if g > 5000:
            P.append("late")
        if cut:
            continue
        d = unhop(r[1:])
        if abs(r[0] - 900) <= 35 and d == NO:
            e["reply"] = {"kind": "no"}
            if e["state"] == "good":
                P.append("unallowed")
        elif abs(r[0] - 700) <= 35 and d and len(d) == 10:
            if fold(C, d[:6], 251) != und(d[6:]):
                P.append("reply-check")
                continue
            T = und(d[:6])
            e["reply"] = {"kind": "yes", "total": T}
            if e["state"] != "good":
                P.append("unallowed")
            elif T != sum(e["request"]["data"]):
                P.append("wrong-total")
            won = len(P) == p0
        else:
            P.append("malformed")
    if bursts and not bursts[-1][2]:
        if prev == "ask" and endhigh <= 5000:
            P.append("cut")
        if X and nxt() and endhigh > 16000:
            P.append("retry-late")
    return X, P


def session(rng, msgs, faults=True):
    """returns (runs, expected exchanges, outcomes); random rates, jitter, faults"""
    ra, rb = rng.choice([.975, 1, 1.025]), rng.choice([.975, 1, 1.025])
    ed, exp, outs = [], [], []
    t = rng.randint(2000, 6000)

    def send(t, seq, r):
        for n in seq:
            ed.append(t + rng.uniform(-5, 5))
            t += n * r
        ed.append(t + rng.uniform(-5, 5))
        return t

    for m in msgs:
        for tr in range(3):
            s = ask_digits(m, tr)
            bad = False
            f = rng.random() if faults else 1
            if f < .2:
                i = rng.randrange(len(s))
                s[i] = (s[i] + rng.randint(1, 3)) % 4
                bad = True
            C = und(s[-5:])
            e = send(t, [500] + hops(s), ra)
            x = {"state": "bad-check" if bad else "good", "request": None if bad else m,
                 "try": None if bad else tr, "reply": None}
            exp.append(x)
            if .2 <= f < .4:
                t = e + rng.uniform(8011, 15989)
                res = "silent"
                continue
            q = e + rng.uniform(1011, 4989)
            if bad:
                x["reply"] = {"kind": "no"}
                t, res = send(q, no(), rb), "refused"
            else:
                x["reply"] = {"kind": "yes", "total": sum(m["data"])}
                t, res = send(q, yes(sum(m["data"]), C), rb), "ok"
            t += rng.uniform(2011, 15989)
            if res == "ok":
                break
        outs.append({"result": res, "tries": tr + 1})
    ed = [int(-(-x // 1)) for x in ed]
    runs, p, l = [], 0, 1
    for x in ed + [ed[-1] + rng.randint(5001, 15000)]:
        runs.append([l, x - p])
        p = x
        l ^= 1
    return runs, exp, outs


def rndmsg(rng):
    return {"tag": rng.randrange(16),
            "data": [rng.randrange(256) for _ in range(rng.randint(1, 7))]}


def main():
    m = {"tag": 9, "data": [200, 7]}

    def show(name, runs, start):
        e = [start]
        for n in runs:
            e.append(e[-1] + n)
        print(name, "runs", runs, "edges", e)
        return e[-1]

    for t in (0, 1):
        d = ask_digits(m, t)
        C = und(d[-5:])
        print("try", t, "digits", d, "C", C, "classes", [(n - 100) // 60 for n in ask(m, t)[1:]])
        c, tr = 1, []
        for x in d[:-5]:
            c = (c * K + x + 1) % 1021
            tr.append(c)
        print("  c:", tr)
        y = yes_digits(207, C)
        c, tr = C, []
        for x in y[:6]:
            c = (c * K + x + 1) % 251
            tr.append(c)
        print("  yes digits", y, "R", und(y[6:]), "r:", tr, "classes", [(n - 100) // 60 for n in yes(207, C)[1:]])
    e = show("ASK0", ask(m, 0), 3000)
    show("YES", yes(207, und(ask_digits(m, 0)[-5:])), e + 2500)
    d = ask_digits(m, 0)
    d[4] = (d[4] + 1) % 4
    print("damaged digits", d, "sent C", und(d[-5:]), "computed", fold(1, d[:-5], 1021))
    e = show("ASKbad", [500] + hops(d), 3000)
    e = show("NO", no(), e + 2500)
    e = show("ASK1", ask(m, 1), e + 3000)
    show("YES1", yes(207, und(ask_digits(m, 1)[-5:])), e + 2500)
    for M in (1021, 251):
        print("order of 37 mod", M, next(i for i in range(1, M) if pow(37, i, M) == 1))
    rng = random.Random(1)
    mx = 0
    lo = 10**9
    for _ in range(3000):
        r, e, o = session(rng, [rndmsg(rng) for _ in range(rng.randint(8, 16))])
        x, p = decode(r)
        assert p == [] and x == e, p
        mx = max(mx, sum(n for _, n in r))
        lo = min(lo, min(n for _, n in r))
    print("3000 valid sessions ok; longest", mx, "shortest run", lo)
    w = 500 + sum([340, 280] * 18)
    print("bound: ask", w, "session <=", int(48 * 1.026 * (w + 5000 + 900 + 4 * 340 + 16000)))


if __name__ == "__main__":
    main()
