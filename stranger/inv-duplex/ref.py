"""TALLYHOP: the reference. The codec and the strict decoder are the
inventor's own (inventor/model.py, copied unchanged: dg .. decode). The
organiser added what the round needs around them: the test scripts, the two
reference devices (a live asker and a live answerer, as bench devices), the
encoder (the two devices run against each other) and the broken sessions.

Samples: a list of ints, one per 20 ns (50 MHz); bit 0 is LINE.
Standard library only.
"""
import random   # noqa: F401  (every function gets an rng; the global one is not used)

NAME = "TALLYHOP"
WIRES = ["LINE"]
IDLE = [1]
ASKER, ANSWERER = "asker", "answerer"
RATE_TOL = 0.025
CORNERS = ["nominal", "fast", "slow", "split"]
NMSG = 12

# ------------------------------------------------------------------ the inventor's codec and decoder (model.py)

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


def decode_runs(runs):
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


# ------------------------------------------------------------------ the organiser's part

def decode(samples):
    """(exchanges, problems) of a capture."""
    runs = []
    prev, n = None, 0
    for s in samples:
        b = s & 1
        if b == prev:
            n += 1
        else:
            if prev is not None:
                runs.append([prev, n])
            prev, n = b, 1
    if prev is not None:
        runs.append([prev, n])
    return decode_runs(runs)


def payload_bits(req):
    return 4 + 8 * len(req["data"])


def noise_ok(req, t):
    """Can the last run of this ASK be stretched by one class (60 samples)
    and still be a well-formed burst (so that only its check fails)?"""
    r = ask(req, t)
    k, kp = (r[-1] - 100) // 60, (r[-2] - 100) // 60
    return k <= 3 and k + 1 != kp


def _request(rng, nbytes=None):
    return {"tag": rng.randrange(16),
            "data": [rng.randrange(256) for _ in range(nbytes or rng.randint(1, 7))]}


def script(rng, role="both"):
    """The test: 12 messages. Each is {"request": R, "tries": [...], "damage": [...]}.
    tries[t] says what happens to try t on the wire:
      "ok"    the request arrives whole, the answerer says YES (the message is done);
      "bad"   the request arrives with a failing check, the answerer says NO;
      "lost"  the request arrives whole and no reply comes.
    A list ends with "ok" or has three entries. damage[t] = [digit index, add]
    for a "bad" try when the asker's own burst carries the damage (role
    "answer" and "both"). Role "ask": the damage is noise on the wire, the last
    run stretched by 60 samples (noise_ok); role "answer": no "lost" try (the
    chip under test is the answerer and always replies)."""
    bad, lost = ["bad"], ["lost"] if role != "answer" else ["bad"]
    plans = [["ok"], ["ok"], bad + ["ok"], lost + ["ok"], bad + lost + ["ok"], lost + bad + ["ok"],
             bad + bad + bad, lost + lost + lost, bad + lost + bad, lost + bad + lost]
    while len(plans) < NMSG:
        p = []
        while len(p) < 3:
            p.append(rng.choice(["ok", "ok", "ok", "bad", lost[0]]))
            if p[-1] == "ok":
                break
        plans.append(p)
    rng.shuffle(plans)
    sizes = [1, 7] + [rng.randint(1, 7) for _ in range(NMSG - 2)]
    rng.shuffle(sizes)
    out = []
    for i, p in enumerate(plans):
        n = 0
        while True:
            req = _request(rng, sizes[i])
            if i == 0:
                req["data"] = [255] * len(req["data"])       # the largest total for its size
            if i == 1:
                req["data"] = [0] * len(req["data"])
            if role != "ask" or all(noise_ok(req, t) for t, b in enumerate(p) if b == "bad"):
                break
            n += 1
            if n % 20 == 0:
                sizes[i] = rng.randint(1, 7)
        dmg = []
        for t, b in enumerate(p):
            n = 8 + 4 * len(req["data"])
            dmg.append([rng.randrange(n), rng.randint(1, 3)] if b == "bad" else None)
        out.append({"request": req, "tries": list(p), "damage": dmg})
    return out


messages = script


def expected(scr):
    """The exchanges a strict decoder returns for a correct session of scr."""
    out = []
    for m in scr:
        req = m["request"]
        for t, b in enumerate(m["tries"]):
            if b == "bad":
                out.append({"state": "bad-check", "request": None, "try": None, "reply": {"kind": "no"}})
            else:
                out.append({"state": "good", "request": req, "try": t,
                            "reply": {"kind": "yes", "total": sum(req["data"])} if b == "ok" else None})
    return out


def outcomes(scr):
    """What the asker's user is told, one per message."""
    out = []
    for m in scr:
        last, n = m["tries"][-1], len(m["tries"])
        if last == "ok":
            out.append({"result": "ok", "total": sum(m["request"]["data"]), "tries": n})
        else:
            out.append({"result": "refused" if last == "bad" else "silent", "tries": n})
    return out


def delivered(scr):
    """What the answerer hands its host: every good request it said YES to."""
    return [{"tag": m["request"]["tag"], "data": m["request"]["data"], "try": t}
            for m in scr for t, b in enumerate(m["tries"]) if b == "ok"]


def request_bits(scr):
    """Payload bits of every request on the wire, in order."""
    return [payload_bits(m["request"]) for m in scr for _ in m["tries"]]


def max_clocks(scr):
    """An upper bound on how long the asker talks (samples)."""
    n = 6000
    for m in scr:
        n += len(m["tries"]) * (int(sum(ask(m["request"], 0)[:1]) + 340 * (8 + 4 * len(m["request"]["data"])))
                                + 5300 + 4000 + 16100)
    return int(n * 1.03)


class Timing:
    """One device's clock and choices, from an rng and a corner."""

    def __init__(self, rng, corner, who):
        self.rng, self.corner = rng, corner
        if corner == "nominal":
            self.rate = 1.0
        elif corner == "fast":
            self.rate = 0.975
        elif corner == "slow":
            self.rate = 1.025
        elif corner == "split":
            self.rate = 0.975 if who == "asker" else 1.025
        else:
            self.rate = rng.uniform(0.975, 1.025)

    def jit(self):
        if self.corner in ("nominal", "fast", "slow"):
            return {"nominal": 0, "fast": -5, "slow": 5}[self.corner]
        return self.rng.uniform(-5, 5)

    def edges(self, runs):
        """Edge offsets (samples) of a burst; the first is 0."""
        e, t = [0], 0.0
        for i, n in enumerate(runs):
            t += n * self.rate
            # fast: every run 5 short; slow: 5 long; else each edge off by up to 5
            j = self.jit() if self.corner not in ("fast", "slow") else self.jit() * (i + 1)
            e.append(int(round(t + j)))
        if self.corner not in ("nominal", "fast", "slow"):
            e[-1] = int(round(t + self.rng.uniform(-5, 5)))
        return e

    def reply_delay(self):
        if self.corner == "nominal":
            return 2500
        if self.corner == "fast":
            return 1000
        if self.corner == "slow":
            return 5000
        return self.rng.randint(1000, 5000)

    def gap(self, after_ask):
        lo = 8000 if after_ask else 2000
        if self.corner == "nominal":
            return 10000 if after_ask else 3000
        if self.corner == "fast":
            return lo
        if self.corner == "slow":
            return 16000
        if self.rng.random() < 0.8:
            return self.rng.randint(lo, lo + 4000)
        return self.rng.randint(lo, 16000)


def _nearest(n, noms, tol):
    for i, v in enumerate(noms):
        if abs(n - v) <= tol:
            return i
    return None


def _dev_digits(runs):
    """A device's reading of data runs (nearest class within +-30)."""
    k, o = 0, []
    for n in runs:
        c = _nearest(n, (100, 160, 220, 280, 340), 30)
        if c is None or c == k:
            return None
        o.append((c - k) % 5 - 1)
        k = c
    return o


class Device:
    """A device on LINE, for the bench: step(wires) -> pins it pulls low
    from the next clock. The body is a generator: `w = yield pull`."""

    def __init__(self):
        self.t = -1                 # index of the last sample seen
        self.w = 1
        self.done = False
        self.started = True
        self._g = self.run()
        self._out = next(self._g)

    def step(self, wires):
        if self.done or not self.started:
            return 0
        self.t += 1
        try:
            self._out = self._g.send(wires & 1)
        except StopIteration:
            self.done, self._out = True, 0
        return self._out

    def _idle(self, n):
        for _ in range(n):
            self.w = yield 0

    def _send(self, runs, tm):
        """Pull the burst: the first fall is the next sample."""
        e = tm.edges(runs)
        for i in range(len(runs)):
            for _ in range(e[i + 1] - e[i]):
                self.w = yield 1 - (i & 1)

    def _read(self, first_fall, noise=None):
        """Read a burst whose first low sample is the one just seen. Returns
        (runs, E): E is the sample index of the last rising edge; returns
        after LINE has been high for 600."""
        runs, lvl, n = [], 0, 1
        pull_from = pull_to = -1
        while True:
            self.w = yield 1 if pull_from <= self.t + 1 < pull_to else 0
            if self.w == lvl:
                n += 1
                if lvl == 1 and n >= 600:
                    return runs, self.t - n + 1
            else:
                runs.append(n)
                lvl, n = self.w, 1
                if noise and lvl == 0 and len(runs) == len(noise) - 1 and abs(runs[0] - 500) <= 65:
                    est = (self.t - first_fall) / sum(noise[:-1])
                    pull_from = self.t + 40
                    pull_to = self.t + int(round(noise[-1] * est)) + 60


class Asker(Device):
    """The reference asker: sends the script's messages, reads the replies,
    retries as the spec says. With damage=True a "bad" try is sent with one
    digit changed (the check fails on the wire)."""

    def __init__(self, scr, rng, corner=None, damage=True, lead=2000, **broken):
        self.scr, self.tm, self.damage, self.lead, self.broken = scr, Timing(rng, corner, "asker"), damage, lead, broken
        self.results = []
        super().__init__()
        self.started = False

    def start(self):
        self.started = True

    def _digits(self, req, t):
        b = self.broken
        if b.get("lsd_first"):
            body = [t] + dg(req["tag"], 2)[::-1] + [x for v in req["data"] for x in dg(v, 4)[::-1]]
            return body + dg(fold(1, body, 1021), 5)[::-1]
        return ask_digits(req, 0 if b.get("no_try_inc") else t)

    def run(self):
        yield from self._idle(self.lead)
        b = self.broken
        for m in self.scr:
            req, res = m["request"], None
            for t in range(3):
                ds = self._digits(req, t)
                if self.damage and t < len(m["tries"]) and m["tries"][t] == "bad":
                    i, a = m["damage"][t]
                    ds[i] = (ds[i] + a) % 4
                C = und(ds[-5:])
                runs = [500] + (hops(ds) if not b.get("absolute") else [100 + 60 * (d + 1) for d in ds])
                yield from self._send(runs, self.tm)
                self.w = yield 0
                while self.w == 0:              # noise may hold LINE low a little longer: E is the edge on the wire
                    self.w = yield 0
                E = self.t
                got, base, after_ask = None, E, True
                while self.t < E + 5200:
                    self.w = yield 0
                    if self.w == 0 and self.t > E:
                        g = self.t - E
                        rr, base = yield from self._read(self.t)
                        after_ask = False
                        d = _dev_digits(rr[1:])
                        if 970 <= g <= 5200 and d is not None:
                            if abs(rr[0] - 900) <= 65 and d == NO:
                                got = "no"
                            elif abs(rr[0] - 700) <= 65 and len(d) == 10 and \
                                    fold(C, d[:6], 251) == und(d[6:]) and und(d[:6]) == sum(req["data"]):
                                got = "yes"
                        break
                res = {"yes": "ok", "no": "refused", None: "silent"}[got]
                gap = self.tm.gap(after_ask)
                if after_ask and "gap_after_none" in b:
                    gap = b["gap_after_none"]
                if not after_ask and got == "no" and "gap_after_no" in b:
                    gap = b["gap_after_no"]
                # the next fall is `gap` after the last rising edge; never start while LINE is low
                while self.t < base + gap - 1:
                    self.w = yield 0
                    if self.w == 0:
                        _, base = yield from self._read(self.t)
                        gap = max(gap, 2000)
                if got == "yes" or t == 2:
                    break
            self.results.append({"result": res, "tries": t + 1} if res != "ok" else
                                {"result": "ok", "total": sum(req["data"]), "tries": t + 1})


class Answerer(Device):
    """The reference answerer: reads LINE and replies as the spec says. It
    follows the script only for what the spec calls things going wrong: a
    "lost" try gets no reply, and with noise=True a "bad" try gets its last
    run stretched by 60 samples on the wire (then the answerer, reading the
    wire like anyone else, finds a failing check and says NO)."""

    def __init__(self, scr, rng, corner=None, noise=False, **broken):
        self.scr, self.tm, self.noise, self.broken = scr, Timing(rng, corner, "answerer"), noise, broken
        self.m = self.k = 0
        self.seen = []
        super().__init__()
        self.started = False

    def start(self):
        self.started = True

    def _peek(self):
        if self.m >= len(self.scr):
            return None, None
        m = self.scr[self.m]
        b = m["tries"][self.k]
        return b, (ask(m["request"], self.k) if (self.noise and b == "bad") else None)

    def _advance(self):
        if self.m >= len(self.scr):
            return
        m = self.scr[self.m]
        b = m["tries"][self.k]
        self.k += 1
        if b == "ok" or self.k >= len(m["tries"]):
            self.m, self.k = self.m + 1, 0

    def run(self):
        n = 0
        while n < 600:
            self.w = yield 0
            n = n + 1 if self.w else 0
        b = self.broken
        while True:
            self.w = yield 0
            if self.w:
                continue
            beh, nz = self._peek()
            runs, E = yield from self._read(self.t, nz)
            if abs(runs[0] - 500) > 65:
                continue
            self._advance()
            d = _dev_digits(runs[1:]) if len(runs) - 1 in range(12, 37, 4) else None
            state = "malformed"
            if d:
                C = und(d[-5:])
                if fold(1, d[:-5], 1021) != C:
                    state = "bad-check"
                elif d[0] < 3:
                    state = "good"
            self.seen.append(state)
            if state == "malformed" or beh == "lost":
                continue
            data = [und(d[i:i + 4]) for i in range(3, len(d) - 5, 4)]
            say_yes = state == "good"
            if b.get("yes_always"):
                say_yes = True
            if b.get("no_always"):
                say_yes = False
            if say_yes:
                tot = (sum(data) + b.get("total_off", 0)) & 0xFFF
                dd = dg(tot, 6)
                reply = [700] + hops(dd + dg(fold(1 if b.get("r_from_one") else C, dd, 251), 4))
            else:
                reply = no()
            D = b.get("delay") or self.tm.reply_delay()
            while self.t < E + D - 1:
                self.w = yield 0
            yield from self._send(reply, self.tm)


def simulate(asker, answerer, tail=6000, limit=4_000_000):
    """The two devices on one wire: the samples of the session."""
    out, w, pa, pb = [], 1, 0, 0
    while len(out) < limit:
        out.append(w)
        pa = asker.step(w)
        pb = answerer.step(w)
        w = 0 if (pa or pb) else 1
        if asker.done:
            break
    for _ in range(tail):
        out.append(w)
        pb = answerer.step(w)
        w = 0 if pb else 1
    return out


def encode(scr, rng, corner=None, tail=6000, **broken):
    """A whole session of scr by the two reference devices (timing from rng,
    or held at a corner). Keyword arguments break one of them (BROKEN)."""
    ab = {k: v for k, v in broken.items() if k in ("lsd_first", "no_try_inc", "absolute", "gap_after_none", "gap_after_no")}
    bb = {k: v for k, v in broken.items() if k not in ab}
    a = Asker(scr, random.Random(rng.getrandbits(64)), corner, damage=True, **ab)
    a.start()
    b = Answerer(scr, random.Random(rng.getrandbits(64)), corner, noise=False, **bb)
    b.start()
    return simulate(a, b, tail)


def _broken(**kw):
    return lambda scr, rng: encode(scr, rng, None, **kw)


BROKEN = {
    "reply_late": _broken(delay=5200),                 # the deadline missed by 4 us
    "reply_early": _broken(delay=900),                 # before the window opens
    "yes_to_bad_check": _broken(yes_always=True),      # the answerer does not check
    "no_to_good": _broken(no_always=True),
    "total_off_by_one": _broken(total_off=1),
    "reply_check_not_bound": _broken(r_from_one=True),  # R started from 1, not from the request's C
    "retry_same_try": _broken(no_try_inc=True),        # a repeat that is not marked
    "retry_too_soon_after_no": _broken(gap_after_no=1500),
    "retry_too_soon_after_silence": _broken(gap_after_none=6000),
    "absolute_lengths": _broken(absolute=True),        # digit = run class, no hop
    "least_significant_digit_first": _broken(lsd_first=True),
}
