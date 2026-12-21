"""g06: Common Read. Times are in 20 ns ticks."""
from fractions import Fraction


NAME = "Common Read"
WIRES = ["A", "B", "D"]
IDLE = [0, 0, 0]
RATE_TOL = 0.02
CORNERS = ["nominal", "fast", "slow"]
MAX_EDGES = 32 + 14
GAP = TAIL = 2300  # last A fall to next A rise or capture end


def messages(rng):
    cases = [
        (0, 0, 0), (0, 0, 1), (127, 7, 0), (127, 7, 1),
        (127, 0, 0), (0, 7, 1), (83, 2, 1), (44, 5, 0),
        (64, 1, 0), (1, 4, 1), (85, 5, 1), (42, 2, 0),
    ]
    cases.extend((rng.randrange(128), rng.randrange(8), rng.randrange(2))
                 for _ in range(4))
    rng.shuffle(cases)
    return [dict(a=a, b=b, s=s) for a, b, s in cases]


def payload_bits(msg):
    return 11


def _wave(msg, fault=None):
    a = [(msg["a"] >> i) & 1 for i in range(6, -1, -1)]
    b = [(msg["b"] >> i) & 1 for i in range(2, -1, -1)]
    shared = msg["s"]
    pa = (sum(a) + shared) % 2
    pb = (sum(b) + shared) % 2
    if fault == "omit shared from A parity":
        pa ^= shared
    if fault == "odd B parity":
        pb ^= 1

    # Collect toggles for both clocks, then merge with actual D changes.
    changes = []
    for t in range(0, 6000, 600):
        changes.extend([(t, 1), (t + 300, 1)])
    high = 475 if fault == "short B high" else 500
    for t in range(50, 6000, 1000):
        changes.extend([(t, 2), (t + high, 2)])

    reads = [
        (12, a[0]), (21, b[0]), (24, a[1]), (36, a[2]), (41, b[1]),
        (48, a[3]), (60, shared), (72, a[4]), (81, b[2]), (84, a[5]),
        (96, a[6]), (101, pb), (108, pa),
    ]
    data = 0
    for us, bit in reads:
        if data != bit:
            changes.append((50 * us - 20, 4))
            data = bit
    if data:
        changes.append((6000 if fault == "late reset" else 5750, 4))
    if shared and fault == "release between reads":
        # Drive low at 60.2 us, restore at 60.8 us. Both reads still pass.
        changes.extend([(3010, 4), (3040, 4)])

    state = 0
    edges = []
    for t, mask in sorted(changes):
        state ^= mask
        edges.append((t, state))
    return edges, 6000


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


BROKEN = {name: _bad_sender(name) for name in (
    "omit shared from A parity", "odd B parity", "short B high",
    "release between reads", "late reset",
)}


def _integer(bits):
    value = 0
    for bit in bits:
        value = (value << 1) | bit
    return value


def _read(group):
    a, b = [], []
    first = last = None
    prev = 0
    for t, word in group:
        if (word ^ prev) & 1:
            if word & 1:
                if first is None:
                    first = t
                a.append(word >> 2)
            else:
                last = t
        if word & ~prev & 2:
            b.append(word >> 2)
        prev = word
    if len(a) != 10 or len(b) != 6:
        raise ValueError("wrong clock counts")
    if a[0] or b[0]:
        raise ValueError("nonzero initial read")
    if a[5] != b[3]:
        raise ValueError("shared reads disagree")
    if sum(a) % 2 or sum(b) % 2:
        raise ValueError("wrong stream parity")
    msg = dict(a=_integer(a[1:5] + a[6:9]), b=_integer(b[1:3] + b[4:5]), s=a[5])
    return msg, first, last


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
