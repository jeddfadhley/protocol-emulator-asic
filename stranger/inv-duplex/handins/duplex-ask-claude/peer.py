"""My own TALLYHOP answerer (from TASK.md) for run_duplex.py. Sees the pins, pulls LINE low.

test["plan"][i][t] describes message i, try t:
  noise   samples LINE is held low after the asker's release (0 = none)
  mode    "auto" (answer as the spec says), "silent", or a broken reply:
          badR badtotal early late badrun repeat mark extra short babble
  start   samples from E to the reply's first falling edge
  rate, jit   the device's rate error and the seed of its edge jitter (+-5, or "+"/"-" extremes)
"""
import random

MARK = {"ask": 500, "yes": 700, "no": 900}


def dig(v, n):
    return [v >> 2 * (n - 1 - i) & 3 for i in range(n)]


def ask_digits(msg, t):
    d = [t] + dig(msg["tag"], 2)
    for b in msg["data"]:
        d += dig(b, 4)
    c = 1
    for x in d:
        c = (c * 37 + x + 1) % 1021
    return d + dig(c, 5), c


def classes(digits):
    k, out = 0, []
    for d in digits:
        k = (k + d + 1) % 5
        out.append(k)
    return out


def reply_r(c, td):
    r = c
    for x in td:
        r = (r * 37 + x + 1) % 251
    return r


def nearest(n):
    k = round((n - 100) / 60)
    # 20, the wire limit, not the 30 a device may use: noise of 21..39 samples would otherwise
    # be answered here yet be malformed to a strict decoder
    return k if 0 <= k <= 4 and abs(n - 100 - 60 * k) <= 20 else None


def read_ask(runs):
    """runs incl. mark -> (state, request, try, C received)"""
    if not 435 <= runs[0] <= 565:
        return None
    ks = [nearest(n) for n in runs[1:]]
    if len(ks) not in range(12, 37, 4) or None in ks:
        return ("malformed",)
    prev, d = 0, []
    for k in ks:
        d.append((k - prev - 1) % 5)
        prev = k
    if 4 in d:
        return ("malformed",)
    c, cr = 1, 0
    for x in d[:-5]:
        c = (c * 37 + x + 1) % 1021
    for x in d[-5:]:
        cr = cr * 4 + x
    if c != cr:
        return ("bad-check", None, None, cr)
    if d[0] == 3:
        return ("malformed",)
    b = d[3:-5]
    data = [b[i] * 64 + b[i + 1] * 16 + b[i + 2] * 4 + b[i + 3] for i in range(0, len(b), 4)]
    return ("good", {"tag": d[1] * 4 + d[2], "data": data}, d[0], cr)


class Peer:
    def __init__(self, test):
        self.msgs = [m["msg"] for m in test["msgs"]]
        self.plan = test["plan"]
        self.t = 0
        self.last = 1
        self.runs, self.edge = [], 0          # the burst being heard
        self.i, self.tr = 0, 0                # message and try expected
        self.pull = []                        # [(from, to)] clocks on which the wire is low
        self.log = []                         # per ASK: (i, try, state, what was sent, valid)
        self.nruns = None

    def step(self, w):
        w &= 1
        t = self.t
        self.t += 1
        mine = bool(self.pull) and self.pull[0][0] <= t
        if w != self.last:
            if self.runs or w == 0 or self.edge:
                if self.hearing:
                    self.runs.append(t - self.edge)
            if w == 0 and not self.hearing and not mine:
                self.hearing, self.runs = True, []
            self.edge, self.last = t, w
            if w == 0 and self.hearing and self.i < len(self.msgs):
                dg, _ = ask_digits(self.msgs[self.i], self.tr)
                if len(self.runs) == len(dg):          # the last data run begins: maybe noise
                    nz = self.plan[self.i][self.tr]["noise"]
                    if nz:
                        n = 100 + 60 * classes(dg)[-1]
                        self.pull = [(t + 50, t + n + nz)]
        if self.hearing and w == 1 and t - self.edge == 600:
            self.hearing = False
            self.answer(self.edge)
        while self.pull and self.pull[0][1] <= t + 1:
            self.pull.pop(0)
        return int(bool(self.pull) and self.pull[0][0] <= t + 1)

    hearing = False

    def answer(self, E):
        a = read_ask(self.runs)
        if a is None or self.i >= len(self.msgs):
            self.log.append(("unexpected", self.runs))
            return
        p = self.plan[self.i][self.tr]
        mode, start = p["mode"], p["start"]
        msg = self.msgs[self.i]
        sent = None
        rng = random.Random(p["jit"]) if not isinstance(p["jit"], str) else None
        if mode == "silent" or a[0] == "malformed":
            pass
        elif a[0] == "bad-check":
            sent, valid = [900] + [100 + 60 * k for k in classes([3, 1, 2, 0])], "no"
        else:
            total = sum(a[1]["data"])
            if mode == "badtotal":
                total ^= 1
            td = dig(total, 6)
            r = reply_r(a[3], td)
            if mode == "badR":
                r ^= 1 << (p["start"] % 8)
            sent, valid = [700] + [100 + 60 * k for k in classes(td + dig(r, 4))], "yes"
        if sent and mode not in ("auto", "silent"):
            valid = None
            if mode == "early":
                start = 700 + start % 200
            elif mode == "late":
                start = 5260 + start % 200
            elif mode == "badrun":
                sent[-3] = 450
            elif mode == "repeat":
                sent[-2] = sent[-3]
            elif mode == "mark":
                sent[0] = 800
            elif mode == "extra":
                sent += [160, 100]
            elif mode == "short":
                sent = sent[:-2]
            elif mode == "babble":
                sent = [700] + [100, 160] * 25
        if sent:
            x, edges = E + start, [E + start]
            for n in sent:
                x += n * (1 + p["rate"])
                edges.append(x)
            j = [0 if i == 0 else (rng.randint(-5, 5) if rng else (5 if (i & 1) == (p["jit"] == "+") else -5))
                 for i in range(len(edges))]
            edges = [round(e) + q for e, q in zip(edges, j)]
            self.pull += [(edges[i], edges[i + 1]) for i in range(0, len(edges), 2)]
        else:
            valid = None
        self.log.append((self.i, self.tr, a[0], mode if sent else "silent", valid))
        if valid == "yes" or self.tr == 2:
            self.i, self.tr = self.i + 1, 0
        else:
            self.tr += 1


def make_peer(test):
    return Peer(test)
