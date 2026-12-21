"""Common Read: strict decoder from SPEC.md. All times are 20 ns ticks."""

from fractions import Fraction

WIRES = ["A", "B", "D"]
LEVELS = 1 << len(WIRES)
RATE_MIN, RATE_MAX = Fraction(49, 50), Fraction(51, 50)
MAX_EDGES = 32 + 13 + 1  # clock edges, distinct later settings and D reset
GAP = FINAL_GAP = 2300
EDGE_ERROR = "missing, extra or misplaced edge (check clocks and D hold)"

A_RISES = range(0, 6000, 600)
B_RISES = range(50, 6000, 1000)
CLOCKS = ([(t, 1) for t in A_RISES] + [(t + 300, -1) for t in A_RISES]
          + [(t, 2) for t in B_RISES] + [(t + 500, -2) for t in B_RISES])


def _waveform(a, b):
    expected = CLOCKS.copy()
    # Only the A read schedules a change for the shared pair.
    settings = [(t - 20, a[i]) for i, t in enumerate(A_RISES) if i]
    settings += [(t - 20, b[i]) for i, t in enumerate(B_RISES) if i not in (0, 3)]
    settings.append((5750, 0))
    data = 0
    for time, bit in sorted(settings):
        if bit != data:
            expected.append((time, 4 if bit else -4))
            data = bit
    return sorted(expected)


def _integer(bits):
    value = 0
    for bit in bits:
        value = 2 * value + bit
    return value


def _frame(edges, errors):
    a = [value >> 2 for _, edge, value in edges if edge == 1]
    b = [value >> 2 for _, edge, value in edges if edge == 2]
    for name, row, size in (("A", a, 10), ("B", b, 6)):
        if len(row) != size:
            errors.append(f"missing or extra {name} clock edges")
        elif sum(row) % 2:
            errors.append(f"wrong {name} parity")
        if row and row[0]:
            errors.append(f"wrong initial zero on {name}")
    if len(a) != 10 or len(b) != 6:
        return None, None
    if a[5] != b[3]:
        errors.append("unequal shared reads")
    message = {"a": _integer(a[1:5] + a[6:9]),
               "b": _integer(b[1:3] + b[4:5]), "s": a[5]}
    return message, _waveform(a, b)


def _groups(samples):
    """Yield bounded edge lists. Signed wire masks encode rise (+) or fall (-)."""
    edges = []
    errors = {}
    previous = 0
    low_since = 0
    for tick, value in enumerate(samples):
        if type(value) is not int or not 0 <= value < LEVELS:
            errors.setdefault("invalid sample", tick)
            continue
        if value == previous:
            continue
        if previous == 0 and edges and tick - low_since >= 1000:
            yield edges, errors
            edges, errors = [], {}
        if value == 0:
            low_since = tick

        changed = previous ^ value
        if changed & (changed - 1):
            errors.setdefault("simultaneous edges", tick)
        if len(edges) < MAX_EDGES:
            edges.append((tick, value - previous, value))
        else:
            errors.setdefault("extra edges (frame too long)", tick)
        previous = value

    if previous:
        errors["cut-off frame ending high"] = len(samples) - 1
    if edges or errors:
        yield edges, errors


def _rate_bounds(edges, expected):
    """Intersect all pair bounds exactly, delaying Fraction creation."""
    ln, ld = RATE_MIN.numerator, RATE_MIN.denominator
    un, ud = RATE_MAX.numerator, RATE_MAX.denominator
    for j, (time, _) in enumerate(expected):
        tick = edges[j][0]
        for i in range(j):
            d = time - expected[i][0]
            h = tick - edges[i][0]
            if (h - 5) * ld > ln * d:
                ln, ld = h - 5, d
            if (h + 5) * ud < un * d:
                un, ud = h + 5, d
    return Fraction(ln, ld), Fraction(un, ud)


def _decode(samples):
    messages, problems = [], []
    lower, upper = RATE_MIN, RATE_MAX
    gaps = []
    last_fall = None
    for number, (edges, faults) in enumerate(_groups(samples), 1):
        prefix = f"frame {number}: "
        if faults:
            problems.extend(prefix + f"{reason} at tick {tick}"
                            for reason, tick in faults.items())
            last_fall = None
            continue

        errors = []
        message, expected = _frame(edges, errors)
        if expected is not None:
            if [e[1] for e in edges] != [e[1] for e in expected]:
                errors.append(EDGE_ERROR)
            else:
                lo, hi = _rate_bounds(edges, expected)
                if lo > hi:
                    errors.append("no common timing fit for the edges")
                else:
                    lower, upper = max(lower, lo), min(upper, hi)

        # The gap endpoints are clock edges, even when a D edge comes
        # before the first rise or after the last fall.
        first = next((t for t, edge, _ in edges if edge == 1), None)
        if last_fall is not None and first is not None:
            gaps.append((number - 1, Fraction(first - last_fall + 5, GAP)))
        last_fall = next((t for t, edge, _ in reversed(edges) if edge == -1), None)
        problems.extend(prefix + err for err in errors)
        if not errors:
            messages.append(message)

    if last_fall is not None:
        gaps.append((number, Fraction(len(samples) - last_fall + 5, FINAL_GAP)))
    if lower > upper:
        problems.append("no common timing fit across the capture")
    # Gaps contribute only upper bounds. Check each against the final
    # lower bound so a later frame can also invalidate an earlier gap.
    for frame, limit in gaps:
        if limit < lower:
            problems.append(f"frame {frame}: insufficient idle or cut-off capture")
    return ([] if problems else messages), problems


def decode(samples):
    """Return (JSON messages, problems). Any error invalidates the capture."""
    try:
        return _decode(samples)
    except Exception as exc:
        # Also satisfy the non-raising API for unreadable input containers.
        return [], [f"cannot read capture ({type(exc).__name__})"]
