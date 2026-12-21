"""The asker, from TASK.md, for run_duplex.py. TEST.json:
 {"seed": s, "mode": "random|fast|slow|limits|nominal", "msgs": [{"tag", "data",
  "damage": [per try: null or a kind]}], "bits": [...], "clocks": n}"""
import random

KINDS_BAD = ["data", "try", "c", "tag", "try3c"]             # check fails -> NO
KINDS_MAL = ["mid", "over", "under", "rep", "first0", "drop", "dropall", "add", "add4", "try3",
             "glitch", "glitch2", "long", "longlow"]   # -> silence


def digs(v, n):
    return [(v >> 2 * (n - 1 - i)) & 3 for i in range(n)]


def hash_(start, ds, mod):
    for d in ds:
        start = (start * 37 + d + 1) % mod
    return start


def runs_of(ds):
    k, out = 0, []
    for d in ds:
        k = (k + d + 1) % 5
        out.append(100 + 60 * k)
    return out


def ask_digits(tag, data, tr):
    ds = [tr] + digs(tag, 2) + [x for b in data for x in digs(b, 4)]
    return ds + digs(hash_(1, ds, 1021), 5)


class Peer:
    idle_low = 0

    def __init__(self, test):
        self.t = test
        self.r = random.Random(test["seed"])
        self.n = -1
        self.on = False
        self.done = False
        self.low = set()
        self.edges = []
        self.exact = None
        self.cur = 0
        self.sent, self.outcomes = [], []
        self.g = self.script()
        m = test.get("mode", "random")
        self.rate = {"random": self.r.uniform(.975, 1.025), "fast": .975, "slow": 1.025}.get(m, 1.0)
        self.mode = m

    def start(self):
        self.on = True
        self.base = self.n + 1
        self.last = 1
        self.edges_seen = []
        next(self.g)

    def step(self, wires):
        self.n += 1
        if not self.on or self.done:
            return self.cur
        w = wires & 1
        if w != self.last:
            self.edges_seen.append((self.n, w))
            self.last = w
        if self.edges and self.n + 1 >= self.edges[0][0]:
            self.cur = self.edges.pop(0)[1]
        try:
            self.g.send(None)
        except StopIteration:
            self.done = True
            self.cur = 0
        return self.cur

    def edge(self):
        return {"fast": self.r.choice([-5, 5, 0]), "slow": self.r.choice([-5, 5, 0]), "nominal": 0,
                "limits": 0}.get(self.mode, self.r.randint(-5, 5))

    def play(self, start, runs, exact=None):
        """Schedule the runs from clock `start`; returns E."""
        t, low = 0, 1
        self.edges = [(start, 1)]
        prev = start
        for i, x in enumerate(runs):
            if i == exact:                         # a damaged run keeps its length on the wire
                at = prev + x
                t = (at - start) / self.rate
            elif self.mode == "limits":
                lim = 35 if i == 0 else 20
                at = prev + x + (self.r.choice([-lim, lim]) if x in (500, 100, 160, 220, 280, 340) else 0)
            else:
                t += x
                at = max(prev + 1, start + round(t * self.rate) + self.edge())
            low ^= 1
            self.edges.append((at, low))
            prev = at
        assert low == 0
        return prev

    def damage(self, kind, m, tr):
        r = self.r
        ds = ask_digits(m["tag"], m["data"], tr)
        if kind == "try3":
            return [500] + runs_of(ask_digits(m["tag"], m["data"], 3))
        if kind == "try3c":
            ds = ask_digits(m["tag"], m["data"], 3)
            ds[-1] ^= 1
            return [500] + runs_of(ds)
        pos = {"data": lambda: r.randrange(3, len(ds) - 5), "try": lambda: 0, "tag": lambda: r.choice([1, 2]),
               "c": lambda: r.randrange(len(ds) - 5, len(ds))}
        if kind in pos:
            i = pos[kind]()
            ds[i] = r.choice([d for d in range(3 if i == 0 else 4) if d != ds[i]])
            return [500] + runs_of(ds)
        rs = runs_of(ds)
        i = r.randrange(len(rs))
        if kind == "mid":
            rs[i] += 30
            self.exact = i + 1
        elif kind == "over":
            rs[i] = 340 + 21 + r.randint(0, 60)
            self.exact = i + 1
        elif kind == "under":
            rs[i] = r.randint(1, 66)
        elif kind == "rep":
            i = r.randrange(1, len(rs))
            rs[i] = rs[i - 1]
        elif kind == "first0":
            rs[0] = 100
        elif kind == "drop":
            rs = rs[:-2]
        elif kind == "dropall":
            rs = rs[:r.choice([0, 2, 4, 8])]
        elif kind == "add":
            for _ in range(2):
                rs.append(r.choice([x for x in (100, 160, 220, 280, 340) if x != rs[-1]]))
        elif kind == "add4":
            for _ in range(r.choice([40, 80])):
                rs.append(r.choice([x for x in (100, 160, 220, 280, 340) if x != rs[-1]]))
        elif kind in ("glitch", "glitch2"):       # a 1..n clock pulse inside a run
            w = 1 if kind == "glitch" else r.randint(2, 30)
            a = r.randint(12, max(12, rs[i] - w - 12))
            rs[i:i + 1] = [a, w, rs[i] - a - w]
        elif kind == "long":
            i = r.randrange(0, len(rs) - 1, 2)
            rs[i] = r.randint(400, 560)
        elif kind == "longlow":
            i = r.randrange(1, len(rs), 2)
            rs[i] = r.randint(400, 5000)
        return [500] + rs

    def script(self):
        r, t = self.r, self.t
        yield
        nxt = self.base + 2000 + r.randint(0, 9000)
        for m in t["msgs"]:
            for tr, kind in enumerate(m["damage"]):
                runs = [500] + runs_of(ask_digits(m["tag"], m["data"], tr)) if kind is None else self.damage(kind, m, tr)
                E = self.play(nxt, runs, self.exact)
                self.exact = None
                self.sent.append((nxt, kind, m["tag"], m["data"], tr))
                while self.n < E + 2:
                    yield
                seen = len(self.edges_seen)
                assert self.last == 1
                while self.n < E + 5300 and len(self.edges_seen) == seen:
                    yield
                if len(self.edges_seen) == seen:
                    lo, hi = 8000, 16000
                    last = E
                else:                              # wait for the reply's end
                    while not (self.last == 1 and self.n - self.edges_seen[-1][0] >= 600):
                        yield
                    last = self.edges_seen[-1][0]
                    lo, hi = 2000, 16000
                nxt = last + r.choice([lo + 6, hi - 6, r.randint(lo + 6, hi - 6)])
        while self.n < last + 5300:
            yield


def make_peer(test):
    return Peer(test)


def make_test(seed, mode="random", nm=None, kinds=None):
    r = random.Random(seed * 7919 + 1)
    msgs, bits = [], []
    for _ in range(nm or r.randint(8, 16)):
        n = r.choice([1, 7, r.randint(1, 7)])
        data = [r.choice([0, 255, r.randrange(256), r.randrange(256)]) for _ in range(n)]
        dm = []
        while len(dm) < 3:
            k = None if r.random() < .6 else r.choice(kinds or (KINDS_BAD + KINDS_MAL))
            dm.append(k)
            if k is None:
                break
        msgs.append({"tag": r.randrange(16), "data": data, "damage": dm})
        bits += [4 + 8 * n] * len(dm)
    return {"seed": seed, "mode": mode, "msgs": msgs, "bits": bits, "clocks": 28000 * len(bits) + 40000}
