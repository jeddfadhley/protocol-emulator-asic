"""Pin-only answerer and optional last-run noise for run_duplex.py."""
from itertools import accumulate


def digits(value, count):
    return [value // 4**i % 4 for i in reversed(range(count))]


def number(seq):
    v = 0
    for d in seq:
        v = 4*v + d
    return v


def check(seq, v=1, m=1021):
    for d in seq:
        v = (37*v + d + 1) % m
    return v


def widths(seq):
    k = 0
    result = []
    for d in seq:
        k = (k + d + 1) % 5
        result.append(100 + 60*k)
    return result


def decode(runs):
    k = 0
    seq = []
    for w in runs:
        new = (w - 70) // 60
        assert 0 <= new <= 4 and abs(100 + 60*new - w) <= 20, w
        assert new != k, runs
        seq.append((new - k - 1) % 5)
        k = new
    return seq


def request(msg, attempt):
    ds = [attempt] + digits(msg["tag"], 2)
    for b in msg["data"]:
        ds.extend(digits(b, 4))
    return [500] + widths(ds + digits(check(ds), 5))


def reply(total, c, mode):
    if mode.get("noise"):
        result = [900, 340, 160, 340, 100]
    else:
        ds = digits(total + mode.get("wrong", 0), 6)
        r = check(ds, c, 251) ^ mode.get("corrupt", 0)
        result = [700] + widths(ds + digits(r, 4))
    if "offsets" in mode:
        return [v + delta for v, delta in zip(result, mode["offsets"])]
    if mode.get("extra"):
        result.extend([160, 100])
    if mode.get("short"):
        result = result[:-2]
    # Scale the edge times together. Jitter alternates at both extremes.
    rate = mode.get("rate", 1)
    jitter = mode.get("jitter", 0)
    edges = [round(t*rate) + (-1)**i * jitter for i, t in
             enumerate(accumulate([0] + result))]
    return [b-a for a, b in zip(edges, edges[1:])]


class Peer:
    def __init__(self, test):
        self.plan = iter((entry["msg"], i, mode)
                         for entry in test["msgs"]
                         for i, mode in enumerate(entry["plan"]))
        self.clock = -1
        self.last = 1
        self.edges = []
        self.drive = {}
        self.until = -1

    def start(self):
        self.start_time = self.clock + 1

    def step(self, wires):
        self.clock += 1
        t = self.clock
        line = wires & 1
        if t < self.until:
            assert line == self.drive.get(t, 0) ^ 1, ("collision", t)
        elif line != self.last:
            if not self.edges:
                assert t >= self.start_time + 600
                self.msg, self.attempt, self.mode = next(self.plan)
                self.expected = request(self.msg, self.attempt)
            self.edges.append(t)
            assert len(self.edges) <= len(self.expected) + 1, self.edges
            if len(self.edges) == len(self.expected) and self.mode.get("noise"):
                # Start holding one clock before the expected release.
                release = t + self.expected[-1]
                for sample in range(release - 1, release + self.mode["noise"]):
                    self.drive[sample] = 1
        elif line and self.edges and t - self.edges[-1] == 599:
            self.answer()
            self.edges = []
        self.last = line
        return self.drive.get(t + 1, 0)

    def answer(self):
        e = self.edges[-1]
        runs = [b-a for a, b in zip(self.edges, self.edges[1:])]
        expected = self.expected.copy()
        expected[-1] += self.mode.get("noise", 0)
        assert runs == expected, (self.clock, runs, expected)
        ds = decode(runs[1:])
        assert ds[0] == self.attempt and number(ds[1:3]) == self.msg["tag"]
        data = [number(ds[j:j+4]) for j in range(3, len(ds)-5, 4)]
        assert data == self.msg["data"]
        c = number(ds[-5:])
        bad = c != check(ds[:-5])
        assert bad == bool(self.mode.get("noise"))
        if self.mode.get("silent"):
            return
        t = e + self.mode["gap"]
        for i, w in enumerate(reply(sum(data), c, self.mode)):
            if not i % 2:
                for sample in range(t, t+w):
                    self.drive[sample] = 1
            t += w
        self.until = t + 600


def make_peer(test):
    return Peer(test)
