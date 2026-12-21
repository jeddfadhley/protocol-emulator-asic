"""g05: Last Standing. Times are in 20 ns ticks."""
from fractions import Fraction


NAME = "Last Standing"
WIRES = ["C", "D"]
IDLE = [0, 0]
RATE_TOL = 0.02
CORNERS = ["nominal", "fast", "slow"]
MAX_EDGES = 2 * 33 + 34
GAP = 2100   # last fall to next rise
TAIL = 2050  # last fall to capture end


def messages(rng):
    cases = [
        [0, 0, 0, 0], [7, 7, 7, 7], [1, 0, 2, 4],
        [1, 1, 1, 1], [6, 7, 6, 7], [3, 3, 0, 3],
        [0, 1, 2, 3], [4, 5, 6, 7],
    ]
    # Isolate each index, then exercise changes of order with no ties.
    for i in range(4):
        counts = [0] * 4
        counts[i] = 7
        cases.append(counts)
    cases.append(rng.sample(range(8), 4))
    cases.extend([rng.randrange(8) for _ in range(4)] for _ in range(3))
    rng.shuffle(cases)
    return cases


def payload_bits(msg):
    return 12


def _wave(msg, fault=None):
    cells = []
    live = list(range(4))
    r = 0
    while live:
        survivors = []
        for i in live:
            keep = int(msg[i] > r or (fault == "overflow" and msg[i] == r == 7))
            cells.append(keep)
            if keep:
                survivors.append(i)
        live = survivors[::-1]
        r += 1
    if fault != "omit check":
        cells.append((sum(cells) & 1) ^ (fault == "odd parity"))

    edges = []
    data = 0
    for i, bit in enumerate(cells):
        t = 200 * i
        if data != bit:
            data = bit
            edges.append((t, data << 1))
        edges.append((t + 50, (data << 1) | 1))
        edges.append((t + (100 if fault == "narrow clock" else 150), data << 1))
    end = 200 * len(cells)
    if data:
        edges.append((end, 0))
    return edges, end


def _send(msgs, rng, corner=None, fault=None):
    # Schedule in nominal ticks. Scale absolute times once, then jitter
    # actual transitions only, so repeated levels never make glitches.
    if corner is None:
        ppm = rng.randint(980000, 1020000)
    else:
        ppm = {"nominal": 1000000, "fast": 980000, "slow": 1020000}[corner]

    def scale(t):
        return (t * ppm + 500000) // 1000000

    samples = []
    start = 2000
    for msg in msgs:
        edges, duration = _wave(msg, fault)
        state = 0
        for i, (t, new) in enumerate(edges):
            if corner is None:
                jitter = rng.randint(-2, 2)
            elif corner == "nominal":
                jitter = 0
            else:
                jitter = (2 if i % 2 else -2) * (1 if corner == "fast" else -1)
            when = scale(start + t) + jitter
            samples.extend([state] * (when - len(samples)))
            state = new
        start += duration + 2000
        if corner is None:
            start += rng.randrange(1001)  # up to 20 us extra idle
    samples.extend([0] * (scale(start) - len(samples)))
    return samples


def encode(msgs, rng, corner=None):
    """Return 50 MHz samples, with bit k representing wire k."""
    return _send(msgs, rng, corner)


def _bad_sender(fault):
    def send(msgs, rng):
        return _send(msgs, rng, "nominal", fault)
    return send


BROKEN = {name: _bad_sender(name) for name in
          ("odd parity", "omit check", "narrow clock", "overflow")}


def _read(group):
    bits = []
    first = last = None
    prev = 0
    for t, word in group:
        if (word ^ prev) & 1:
            if word & 1:
                if first is None:
                    first = t
                bits.append(word >> 1)
            else:
                last = t
        prev = word
    if not 5 <= len(bits) <= 33:
        raise ValueError("wrong cell count")
    values = [None] * 4
    pos = 0
    for r in range(8):
        order = range(3, -1, -1) if r % 2 else range(4)
        for i in order:
            if values[i] is not None:
                continue
            if pos >= len(bits) - 1:
                raise ValueError("incomplete rounds or missing parity")
            if bits[pos] == 0:
                values[i] = r
            elif r == 7:
                raise ValueError("survived round seven")
            pos += 1
        if None not in values:
            break
    if pos != len(bits) - 1:
        raise ValueError("extra cells")
    if sum(bits) % 2:
        raise ValueError("wrong parity")
    return values, first, last


def _groups(samples):
    """Split only at long all-low runs. Bound storage even on noisy input."""
    group = []
    prev = 0
    for i, word in enumerate(samples):
        if not isinstance(word, int) or not 0 <= word < (1 << len(WIRES)):
            raise ValueError("invalid sample")
        if word == prev:
            continue
        if (word ^ prev) & ((word ^ prev) - 1):
            raise ValueError("simultaneous edges")
        if group and prev == 0 and i - group[-1][0] >= 1000:
            yield group
            group = []
        group.append((i, word))
        if len(group) > MAX_EDGES:
            raise ValueError("too many edges in a frame")
        prev = word
    if prev:
        raise ValueError("capture ended high")
    if group:
        yield group


def _fit(group, ideal, lo, hi):
    # Compare the full waveform, including D edges between sampling instants.
    if len(group) != len(ideal):
        raise ValueError("wrong number of edges")
    for i, (t, word) in enumerate(group):
        u, expected = ideal[i]
        if word != expected:
            raise ValueError("wrong edge sequence")
        for j in range(i):
            h = t - group[j][0]
            d = u - ideal[j][0]
            # Use cross products to avoid allocating two fractions per pair.
            if (h - 5) * lo.denominator > d * lo.numerator:
                lo = Fraction(h - 5, d)
            if (h + 5) * hi.denominator < d * hi.numerator:
                hi = Fraction(h + 5, d)
            if lo > hi:
                raise ValueError("inconsistent timing")
    return lo, hi


def decode(samples):
    """Accept only a complete capture. Discard all messages on error."""
    out = []
    lo, hi = Fraction(49, 50), Fraction(51, 50)
    last_fall = None
    try:
        for group in _groups(samples):
            msg, rise, fall = _read(group)
            if last_fall is not None:
                hi = min(hi, Fraction(rise - last_fall + 5, GAP))
                if hi < lo:
                    raise ValueError("short interframe idle")
            ideal, _ = _wave(msg)
            lo, hi = _fit(group, ideal, lo, hi)
            last_fall = fall
            out.append(msg)
        if last_fall is not None and Fraction(len(samples) - last_fall + 5, TAIL) < lo:
            raise ValueError("short final idle")
    except (TypeError, ValueError) as exc:
        return [], [str(exc)]
    return out, []
