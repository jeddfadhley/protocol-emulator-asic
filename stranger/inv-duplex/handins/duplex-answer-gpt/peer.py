"""Model of an asker for run_duplex.py. Times are relative to start()."""

import random


def digits(value, width):
    return [(value >> (2*i)) & 3 for i in reversed(range(width))]


def check(seed, seq, modulus):
    for d in seq:
        seed = (37 * seed + d + 1) % modulus
    return seed


def lengths(mark, seq):
    k = 0
    runs = [mark]
    for d in seq:
        k = (k + d + 1) % 5
        runs.append(100 + k * 60)
    return runs


def encode(item):
    ds = [item["try"]] + digits(item["tag"], 2)
    for byte in item["data"]:
        ds.extend(digits(byte, 4))
    c = check(1, ds, 1021)
    ds.extend(digits(c, 5))
    if "flip" in item:
        ds[item["flip"]] ^= 1
    if "wrong_c" in item:
        assert c != item["wrong_c"]
        ds[-5:] = digits(item["wrong_c"], 5)
    ask = lengths(500, ds)
    if "fault" in item:
        f = item["fault"]
        if f == "repeat":
            ask[4] = ask[3]
        elif f == "first":
            ask[1] = 100
        elif f == "length":
            ask[6] = 400
        elif f == "mark":
            ask[0] = 700
        elif f == "over":
            ask.extend([100, 160, 220, 280])
        elif f == "short":
            ask = ask[:-2]
        else:
            assert f == "try" and item["try"] == 3
        return ask, []
    if "flip" in item or "wrong_c" in item:
        return ask, [900, 340, 160, 340, 100]
    total = digits(sum(item["data"]), 6)
    return ask, lengths(700, total + digits(check(c, total, 251), 4))


def timed(runs, item, rng):
    if item.get("limits"):
        signs = item["limits"]
        return [v + (20 if i else 35)*signs[i % len(signs)] for i, v in enumerate(runs)]
    phase = 0
    edges = [0]
    for i, width in enumerate(runs):
        phase += width * item.get("rate", 1)
        j = item.get("jitter", 0)
        delta = rng.randint(-5, 5) if j == "random" else (-1)**i * j
        edges.append(round(phase) + delta)
    return [b-a for a, b in zip(edges, edges[1:])]


class Asker:
    def __init__(self, test):
        self.items = iter(test["items"])
        self.rng = random.Random(test.get("seed", 7))
        self.now = None
        self.done = False
        self.gaps = []

    def advance(self, edge):
        item = next(self.items, None)
        if item is None:
            self.done = True
            return
        runs, self.reply = encode(item)
        self.ask = timed(runs, item, self.rng)
        self.edge = edge + item["gap"]
        self.low = 0
        self.index = -1
        self.responding = False

    def start(self):
        self.now = 0
        self.advance(0)

    def step(self, wires):
        if self.now is None:
            return 0
        high = wires & 1
        now = self.now
        self.now += 1
        if self.done:
            assert high, ("extra burst", now)
            return 0
        if self.index < len(self.ask):
            assert high == 1-self.low, ("unexpected drive", now)
            if self.now == self.edge:
                self.index += 1
                self.low ^= 1
                if self.index == len(self.ask):
                    self.e = self.edge
                    self.prev = 1
                    self.nr = 0
                else:
                    self.edge += self.ask[self.index]
            return self.low
        if not self.reply:
            assert high, ("should be silent", now)
            if now - self.e == 6000:
                self.advance(self.e)
            return 0
        if high != self.prev:
            if not self.responding:
                gap = now-self.e
                assert 1000 <= gap <= 5000, gap
                self.gaps.append(gap)
                self.responding = True
            else:
                measured = now-self.edge
                expected = self.reply[self.nr]
                assert measured == expected, (self.nr, measured, expected, self.ask, self.reply)
                self.nr += 1
                if self.nr == len(self.reply):
                    self.advance(now)
                    return 0
            self.edge = now
            self.prev = high
        elif self.responding:
            assert now - self.edge <= self.reply[self.nr], ("run too long", now, self.nr)
        else:
            assert now-self.e <= 5000, ("silent", self.ask)
        return 0


def make_peer(test):
    return Asker(test)
