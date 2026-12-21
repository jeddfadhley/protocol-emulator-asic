"""g02: Change Portrait. Reference sender and strict receiver."""

from fractions import Fraction

NAME = "Change Portrait"
WIRES = ["DATA"]
IDLE = [0]
RATE_TOL = 0.02
CORNERS = ["nominal", "fast", "slow"]


def messages(rng):
    """Include every isolated change in both directions and all tail sizes."""
    pairs = [(0, 0), (15, 15), (0, 15), (15, 0), (10, 5), (10, 6)]
    for mask in (8, 4, 2, 1):
        base = rng.randrange(16) & ~mask
        pairs.append((base, base | mask))
        pairs.append((base | mask, base))
    before = rng.randrange(16)
    pairs.append((before, before ^ (15 ^ (1 << rng.randrange(4)))))
    pairs.append((rng.randrange(16), rng.randrange(16)))
    rng.shuffle(pairs)
    return [{"earlier": x, "later": y} for x, y in pairs]


def payload_bits(msg):
    return 8


def _waveform(msg, fault):
    x, y = msg["earlier"], msg["later"]
    a, o = x & y, x | y
    if fault == "maps":
        # A stuck high AND output and stuck low OR output on the top switch.
        a |= 8
        o &= 7
    bits = [(v >> i) & 1 for v in (a, o) for i in (3, 2, 1, 0)]
    bits.extend((x >> i) & 1 for i in (3, 2, 1, 0) if ((a ^ o) >> i) & 1)
    bits.append((sum(bits) & 1) ^ int(fault == "odd"))
    halves = [1, 1, 0] if fault == "start" else [1, 1, 1, 0]
    for bit in bits:
        halves.extend((1 - bit, bit))
    halves.extend((1, 0) if fault == "stop" else (0, 1))

    edges = []
    level = 0
    for index, new_level in enumerate(halves + [0]):
        if new_level != level:
            edges.append((100 * index, new_level))
            level = new_level
    return edges, 100 * len(halves)


def _render(msgs, rng, corner=None, fault=None):
    # Keep absolute ideal positions in ten-thousandths of a tick. Round
    # only when choosing the observed index of an individual edge.
    unit = 10_000
    if corner is None:
        rate = rng.randint(9800, 10200)
    else:
        rate = {"nominal": unit, "fast": 9800, "slow": 10200}[corner]
    start = 1200 * unit
    samples = []
    level = 0
    for msg in msgs:
        edges, duration = _waveform(msg, fault)
        for i, (offset, new_level) in enumerate(edges):
            ideal = start + offset * rate
            floor, rem = divmod(ideal, unit)
            if corner is None:
                tick = rng.randint(floor + bool(rem) - 2, floor + 2)
            elif corner == "nominal":
                tick = floor
            else:
                # Opposite extremes on adjacent edges exercise both bounds.
                tick = floor + (2 if (i % 2 == 0) == (corner == "fast") else -2)
            samples.extend([level] * (tick - len(samples)))
            level = new_level
        start += (duration + 2000) * rate
        if corner is None:
            start += rng.randint(0, 500) * unit
    samples.extend([0] * ((start + unit - 1) // unit - len(samples)))
    return samples


def encode(msgs, rng, corner=None):
    """Return one 50 MHz capture, including the last idle."""
    return _render(msgs, rng, corner)


BROKEN = {
    "impossible_switch": lambda msgs, rng: _render(msgs, rng, fault="maps"),
    "odd_parity": lambda msgs, rng: _render(msgs, rng, fault="odd"),
    "reversed_stop": lambda msgs, rng: _render(msgs, rng, fault="stop"),
    "short_start": lambda msgs, rng: _render(msgs, rng, fault="start"),
}


class _Timing:
    """Intersect exact constraints on one rate shared by all bursts."""

    def __init__(self):
        self.low = Fraction(98, 100)
        self.high = Fraction(102, 100)

    def burst(self, edges, nominal):
        for i, (tick, _) in enumerate(edges):
            for j in range(i):
                d = tick - edges[j][0]
                n = nominal[i] - nominal[j]
                self.low = max(self.low, Fraction(d - 4, n))
                self.high = min(self.high, Fraction(d + 4, n))
                if self.low > self.high:
                    raise ValueError(f"inconsistent edge timing at tick {tick}")

    def gap(self, actual, minimum):
        self.high = min(self.high, Fraction(actual + 4, minimum))
        if self.low > self.high:
            raise ValueError("insufficient idle")


def _bursts(samples):
    edges = []
    prev = 0
    for tick, level in enumerate(samples):
        if not isinstance(level, int) or not 0 <= level <= 1:
            raise ValueError(f"invalid sample at tick {tick}")
        if level == prev:
            continue
        if tick == 0:
            raise ValueError("missing initial idle")
        if edges and prev == 0 and tick - edges[-1][0] >= 1000:
            yield edges
            edges = []
        edges.append((tick, level))
        if len(edges) > 33:
            raise ValueError("too many edges in burst")
        prev = level
    if edges:
        if prev:
            raise ValueError("capture ends before return to idle")
        yield edges


def _expand(edges):
    halves = []
    nominal = [0]
    for i, (tick, level) in enumerate(edges[:-1]):
        width = edges[i + 1][0] - tick
        if i == 0:
            if not 290 <= width <= 310:
                raise ValueError("wrong start pulse")
            count = 3
        elif 94 <= width <= 106:
            count = 1
        elif 192 <= width <= 208:
            count = 2
        else:
            raise ValueError(f"invalid run at tick {tick}")
        halves.extend([level] * count)
        nominal.append(len(halves) * 100)
    return halves, nominal


def _unpack(halves):
    if halves[:4] != [1, 1, 1, 0] or halves[-2:] != [0, 1]:
        raise ValueError("wrong start or stop")
    if not 24 <= len(halves) <= 32 or len(halves) % 2:
        raise ValueError("wrong number of halves")
    bits = []
    for i in range(4, len(halves) - 2, 2):
        if halves[i] == halves[i + 1]:
            raise ValueError("invalid Manchester pair")
        bits.append(halves[i + 1])

    directions = bits[8:-1]
    used = earlier = later = 0
    for a, o in zip(bits[:4], bits[4:8]):
        if a > o:
            raise ValueError("AND one under OR zero")
        if a == o:
            x = y = a
        else:
            if used == len(directions):
                raise ValueError("missing direction")
            x = directions[used]
            y = 1 - x
            used += 1
        earlier = 2 * earlier + x
        later = 2 * later + y
    if used != len(directions):
        raise ValueError("extra directions")
    if sum(bits) & 1:
        raise ValueError("parity mismatch")
    return {"earlier": earlier, "later": later}


def decode(samples):
    """Return all messages in order or discard the capture on first error."""
    timing = _Timing()
    out = []
    last = None
    try:
        for edges in _bursts(samples):
            if last is not None:
                timing.gap(edges[0][0] - last, 2000)
            halves, nominal = _expand(edges)
            timing.burst(edges, nominal)
            out.append(_unpack(halves))
            last = edges[-1][0]
        if last is not None:
            timing.gap(len(samples) - last, 2000)
    except (ValueError, TypeError) as error:
        return [], [str(error)]
    return out, []
