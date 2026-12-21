"""g08 Trailheads. One sample per 20 ns on DATA."""
from itertools import groupby

NAME = "Trailheads"
WIRES = ["DATA"]
IDLE = [0]
RATE_TOL = 0.02
CORNERS = ["nominal", "fast", "slow"]


def messages(rng):
    """Every cut count, both directions at the limits and mixed random paths."""
    paths = [
        [0] * 6, [15] * 6,
        [0, 1, 2, 3, 4, 5], [15, 14, 13, 12, 11, 10],
        [0, 15, 0, 15, 0, 15], [2, 3, 3, 11, 10, 9],
        [0, 15, 14, 13, 14, 15], [15, 0, 1, 1, 0, 0],
        [7, 6, 8, 9, 7, 6], [5, 7, 5, 4, 3, 1],
        [2, 0, 15, 14, 0, 2], [1, 0, 1, 0, 1, 15],
    ]
    for count in (1, 2, 3):
        cuts = rng.sample(range(5), count)
        path = [rng.randrange(16)]
        for i in range(5):
            choices = [x for x in range(16) if (abs(x - path[-1]) > 1) == (i in cuts)]
            path.append(rng.choice(choices))
        paths.append(path)
    paths.append([rng.randrange(16) for _ in range(6)])
    rng.shuffle(paths)
    return paths


def payload_bits(msg):
    return 24


def _bits(path, fault=None):
    codes = []
    starts = [0]
    for i in range(5):
        delta = path[i + 1] - path[i]
        if abs(delta) > 1:
            codes.append(3)
            starts.append(i + 1)
        else:
            codes.append(delta + 1)
    starts.append(6)
    anchors = [path[a if j % 2 == 0 else b - 1]
               for j, (a, b) in enumerate(zip(starts, starts[1:]))]

    # Diagnostic frames with valid lengths and parity isolate semantic errors.
    if fault == "wrap":
        # Treat 0 -> 15 as a decrement followed by four holds.
        codes, anchors = [0, 1, 1, 1, 1], [0]
    elif fault == "extra_cut":
        # Restart a constant path after its first reading.
        codes, anchors = [3, 1, 1, 1, 1], [path[0], path[0]]

    bits = [v >> k & 1 for v in codes for k in (1, 0)]
    bits.extend(v >> k & 1 for v in anchors for k in (3, 2, 1, 0))
    bits.append((sum(bits) & 1) ^ int(fault == "odd"))
    bits.append(int(fault != "wrong_stop"))
    return bits


def _send(msgs, rng, corner, fault=None):
    def gap():
        return 2000 + (rng.randint(0, 2000) if corner is None else 0)

    def parts():
        yield 0, gap()
        for path in msgs:
            yield 1, 200 if fault == "short_start" else 300
            yield 0, 100
            for b in _bits(path, fault):
                yield 1 - b, 100
                yield b, 100
            yield 0, gap()

    # Group equal halves before applying jitter so hidden boundaries add none.
    if corner is None:
        rate = rng.uniform(1 - RATE_TOL, 1 + RATE_TOL)
    else:
        rate = {"nominal": 1, "fast": 1 - RATE_TOL, "slow": 1 + RATE_TOL}[corner]
    out = []
    t = 0
    runs = groupby(parts(), key=lambda part: part[0])
    for i, (value, run) in enumerate(runs):
        t += sum(length for _, length in run)
        if corner is None:
            jitter = rng.randint(-2, 2)
        else:
            jitter = {"nominal": 0, "fast": 2, "slow": -2}[corner] * (-1 if i % 2 else 1)
        end = round(t * rate) + jitter
        out.extend([value] * (end - len(out)))
    return out


def encode(msgs, rng, corner=None):
    return _send(msgs, rng, corner)


BROKEN = {
    name: (lambda msgs, rng, fault=name: _send(msgs, rng, None, fault))
    for name in ("odd", "wrap", "extra_cut", "wrong_stop", "short_start")
}


def _readings(bits):
    codes = [2 * a + b for a, b in zip(bits[:10:2], bits[1:10:2])]
    if len(bits) != 12 + 4 * (1 + codes.count(3)):
        raise ValueError("wrong number of bits")
    if bits[-1] != 1:
        raise ValueError("missing stop")
    if sum(bits[:-1]) % 2:
        raise ValueError("odd parity")

    result = []
    offsets = [0]
    pos = 10
    for code in codes + [3]:  # Sentinel closes the final stretch.
        if code != 3:
            offsets.append(offsets[-1] + code - 1)
            continue
        a, b, c, d = bits[pos:pos + 4]
        anchor = 8 * a + 4 * b + 2 * c + d
        # Offsets are measured from the left. Align the chosen endpoint.
        right = ((pos - 10) // 4) % 2
        left_value = anchor - (offsets[-1] if right else 0)
        stretch = [left_value + offset for offset in offsets]
        if min(stretch) < 0 or max(stretch) > 15:
            raise ValueError("reading outside 0..15")
        if result and abs(result[-1] - stretch[0]) < 2:
            raise ValueError("unnecessary cut")
        result.extend(stretch)
        pos += 4
        offsets = [0]
    return result


def _frame(halves):
    if halves[:4] != [1, 1, 1, 0]:
        raise ValueError("bad preamble")
    if len(halves) % 2:
        raise ValueError("incomplete bit")
    bits = []
    for i in range(4, len(halves), 2):
        if halves[i] == halves[i + 1]:
            raise ValueError("bad Manchester pair")
        bits.append(halves[i + 1])
    return _readings(bits)


def decode(samples):
    """Validate run lengths before expanding, with at most 76 halves saved."""
    try:
        runs = groupby(samples)
        first = next(runs, None)
        if first is None:
            return [], []
        if first[0] != 0:
            return [], ["missing initial idle"]
        paths, halves = [], []
        for value, run in runs:
            if not isinstance(value, int) or value not in (0, 1):
                return [], ["invalid sample"]
            n = sum(1 for _ in run)
            if value == 0 and n >= 1956:
                paths.append(_frame(halves))
                halves = []
            elif not halves:
                if value != 1 or not 290 <= n <= 310:
                    return [], ["bad preamble high"]
                halves = [1, 1, 1]
            elif 94 <= n <= 106:
                halves.append(value)
            elif 192 <= n <= 208:
                halves.extend([value, value])
            else:
                return [], ["invalid run duration"]
            if len(halves) > 76:
                return [], ["frame too long"]
        if halves:
            return [], ["missing final idle"]
        return paths, []
    except (ValueError, TypeError) as exc:
        return [], [str(exc)]
