"""Change Portrait (g02), decoded from SPEC.md.

Samples are DATA at 50 MHz. Edge positions are sample indices.
"""

from fractions import Fraction

WIRES = ["DATA"]

# At most 32 halves. The first three form one run, so there are at
# most 30 runs between the opening rise and the return to idle.
_MAX_EDGES = 31


def _bursts(samples, problems):
    """Yield edge times (starting with a rise), gap end, and final flag."""
    edges = []
    previous = 0
    last_change = 0
    end = 0
    for end, level in enumerate(samples, 1):
        tick = end - 1
        if not isinstance(level, int) or level not in (0, 1):
            level = -1
        if level == previous:
            continue
        if tick == 0:
            problems.append("missing initial idle")
        if previous == 0 and tick - last_change >= 1000:
            if edges:
                yield edges, tick, False
            edges = []
        # An unknown level spoils this burst. Resume diagnostics at the
        # next split, without guessing any missing transitions.
        if level == -1 and edges is not None:
            problems.append(f"tick {tick}: nonbinary sample")
            edges = None
        # Retain one excess edge to mark overflow, even in dense noise.
        if edges is not None and len(edges) <= _MAX_EDGES:
            edges.append(tick)
        last_change = tick
        previous = level
    if edges:
        if previous:
            problems.append("truncation: missing return to idle")
        yield edges, end, True


def _expand(edges, errors):
    """Expand complete runs and record a nominal time for each edge."""
    halves = []
    nominal = [0]
    for i in range(1, len(edges)):
        width = edges[i] - edges[i - 1]
        if i == 1:
            if not 290 <= width <= 310:
                errors.append(f"wrong start: invalid high run of {width} ticks")
                return None, None
            count = 3
        elif 94 <= width <= 106:
            count = 1
        elif 192 <= width <= 208:
            count = 2
        else:
            errors.append(f"invalid run of {width} ticks at tick {edges[i - 1]}")
            return None, None
        halves.extend([i % 2] * count)
        nominal.append(len(halves) * 100)
    return halves, nominal


def _message(halves, errors):
    if halves[:4] != [1, 1, 1, 0]:
        errors.append("wrong start")
    if halves[-2:] != [0, 1]:
        errors.append("wrong stop")
    if len(halves) < 24 or len(halves) > 32 or len(halves) % 2:
        errors.append(f"wrong length: {len(halves)} halves (extra or truncated data)")
        return

    bits = []
    valid_pairs = True
    for i in range(4, len(halves) - 2, 2):
        if halves[i] == halves[i + 1]:
            errors.append(f"invalid Manchester pair at half {i}")
            valid_pairs = False
        bits.append(halves[i + 1])
    if not valid_pairs:
        return

    if sum(bits) % 2:
        errors.append("failed parity")
    changes = 0
    for i in range(4):
        a, o = bits[i], bits[i + 4]
        if a > o:
            errors.append(f"illegal map pair 10 at switch weight {8 >> i}")
        changes += a ^ o
    expected = 24 + 2 * changes
    if len(halves) != expected:
        errors.append(f"wrong length: expected {expected} halves, got {len(halves)}")
    if errors:
        return

    earlier = later = 0
    direction = 8
    for a, o in zip(bits[:4], bits[4:8]):
        if a != o:
            a = bits[direction]
            o = 1 - a
            direction += 1
        earlier = 2 * earlier + a
        later = 2 * later + o
    return {"earlier": earlier, "later": later}


def _rate_bounds(actual, nominal):
    """Intersect all pair constraints exactly, with a free origin per burst."""
    lo, ld = 98, 100
    hi, hd = 102, 100
    for j, t in enumerate(actual):
        for i in range(j):
            d = t - actual[i]
            n = nominal[j] - nominal[i]
            if (d - 4) * ld > lo * n:
                lo, ld = d - 4, n
            if (d + 4) * hd < hi * n:
                hi, hd = d + 4, n
    return Fraction(lo, ld), Fraction(hi, hd)


def _decode(samples):
    messages, problems, gaps = [], [], []
    lower, upper = Fraction(98, 100), Fraction(102, 100)
    for edges, end, final in _bursts(samples, problems):
        start = edges[0]
        if len(edges) > _MAX_EDGES:
            problems.append(f"tick {start}: wrong length (too many edges)")
            continue
        if len(edges) % 2:
            # A final rising edge leaves an incomplete high run.
            problems.append(f"tick {start}: truncated burst")
            continue
        gaps.append((start, Fraction(end - edges[-1] + 4, 2000), final))
        errors = []
        halves, nominal = _expand(edges, errors)
        if halves is not None:
            low, high = _rate_bounds(edges, nominal)
            lower, upper = max(lower, low), min(upper, high)
            message = _message(halves, errors)
            if not errors:
                messages.append(message)
        problems.extend(f"tick {start}: {e}" for e in errors)

    for start, limit, final in gaps:
        upper = min(upper, limit)
        if limit < lower:
            issue = "truncation: insufficient final idle" if final else "short interburst idle"
            problems.append(f"tick {start}: {issue}")
    if lower > upper:
        problems.append("empty rate intersection")
    return ([] if problems else messages), problems


def decode(samples):
    """Return (messages, problems). Any failure invalidates the whole capture."""
    try:
        return _decode(samples)
    except Exception as exc:
        return [], [f"unreadable capture ({type(exc).__name__})"]
