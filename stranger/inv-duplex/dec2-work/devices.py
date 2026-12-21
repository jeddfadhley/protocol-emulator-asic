"""Two TALLYHOP devices for generating test captures. Times are in samples."""

from itertools import accumulate


def quads(value, count):
    return [(value >> (2 * i)) & 3 for i in reversed(range(count))]


def unpack(digits):
    return int("".join(map(str, digits)), 4)


def check(body, seed=1, modulus=1021):
    for digit in body:
        seed = (37 * seed + 1 + digit) % modulus
    return seed


def frame(mark, digits):
    hops = accumulate(d + 1 for d in digits)
    return [mark] + [100 + 60 * (h % 5) for h in hops]


NO = [900, 340, 160, 340, 100]


def yes(total, c, damage=False):
    body = quads(total, 6)
    r = check(body, c, 251)
    return frame(700, body + quads(r ^ int(damage), 4))


class Device:
    def __init__(self, scale=1, rng=None):
        self.scale = scale
        self.rng = rng

    def send(self, lengths):
        edges = [round(t * self.scale) for t in accumulate([0] + lengths)]
        if self.rng:
            edges = [e + self.rng.randint(-5, 5) for e in edges]
        return [b - a for a, b in zip(edges, edges[1:])]

    def read(self, lengths, mark):
        if not lengths or abs(lengths[0] / self.scale - mark) > 65:
            return None
        digits = []
        prev = 0
        for n in lengths[1:]:
            matches = [k for k in range(5) if abs(n / self.scale - 100 - 60*k) <= 30]
            if not matches or matches[0] == prev:
                return None
            k = matches[0]
            digits.append((k - prev) % 5 - 1)
            prev = k
        return digits


class Asker(Device):
    def ask(self, attempt, tag, data, flip=None):
        body = [attempt] + quads(tag, 2)
        for byte in data:
            body.extend(quads(byte, 4))
        self.c = check(body)
        self.total = sum(data)
        digits = body + quads(self.c, 5)
        if flip is not None:
            digits[flip] ^= 1
        return self.send(frame(500, digits))

    def receive(self, delay, reply):
        if not 970 <= delay / self.scale <= 5200:
            return "silent"
        if self.read(reply, 900) == [3, 1, 2, 0]:
            return "refused"
        digits = self.read(reply, 700)
        if digits and len(digits) == 10 and unpack(digits[:6]) == self.total:
            if check(digits[:6], self.c, 251) == unpack(digits[6:]):
                return "ok"
        return "silent"

    def message(self, tag, data, answerer, actions, gap=3000):
        """Generate (gap, burst) pairs up to success or exhaustion of retries."""
        bursts = []
        for attempt in range(3):
            action, delay = actions[attempt]
            ask = self.ask(attempt, tag, data, -1 if action == "damage" else None)
            bursts.append((gap, ask))
            reply = None if action == "drop" else answerer.answer(ask)
            if reply:
                bursts.append((delay, reply))
            result = self.receive(delay, reply)
            if result == "ok":
                break
            gap = 3000 if result == "refused" else 10000
        return bursts, result


class Answerer(Device):
    def answer(self, request):
        digits = self.read(request, 500)
        if not digits or len(digits) not in range(12, 37, 4):
            return None
        c = unpack(digits[-5:])
        if c != check(digits[:-5]):
            return self.send(NO)
        if digits[0] == 3:
            return None
        data = unpack(digits[3:-5]).to_bytes((len(digits) - 8) // 4, "big")
        return self.send(yes(sum(data), c))


def capture(*bursts, tail=6000):
    samples = []
    for gap, lengths in bursts:
        samples.extend([1] * gap)
        for i, length in enumerate(lengths):
            samples.extend([i % 2] * length)
    samples.extend([1] * tail)
    return samples
