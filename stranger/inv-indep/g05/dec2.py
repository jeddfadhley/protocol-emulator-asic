"""Last Standing: strict decoder from SPEC.md. All times are 20 ns ticks."""

from fractions import Fraction

WIRES = ["C", "D"]
LEVELS = 1 << len(WIRES)
RATE_MIN, RATE_MAX = Fraction(49, 50), Fraction(51, 50)
MAX_EDGES = 33 * 3 + 1  # two clock edges and at most one D change per cell, plus reset
GAP, FINAL_GAP = 2100, 2050
EDGE_ERROR = "missing, extra or misplaced edge (D must hold through each cell)"


def _waveform(bits):
    expected = []
    data = 0
    for i, bit in enumerate(bits):
        start = 200 * i
        if bit != data:
            expected.append((start, 2 if bit else -2))
            data = bit
        expected.append((start + 50, 1))
        expected.append((start + 150, -1))
    if data:
        expected.append((200 * len(bits), -2))
    return expected


def _frame(edges, errors):
    bits = [value >> 1 for _, edge, value in edges if edge == 1]
    if not 5 <= len(bits) <= 33:
        errors.append("missing or extra clock cells (expected 5 through 33)")
        return None, None

    counts = [None] * 4
    pos = 0
    for r in range(8):
        order = range(4) if r % 2 == 0 else range(3, -1, -1)
        for index in order:
            if counts[index] is not None:
                continue
            if pos == len(bits):
                errors.append("cut-off round (missing cells)")
                return None, _waveform(bits)
            if bits[pos] == 0:
                counts[index] = r
            elif r == 7:
                errors.append(f"illegal survival of index {index} in round 7")
            pos += 1
        if None not in counts:
            break

    if pos == len(bits):
        errors.append("missing parity cell")
    else:
        if sum(bits[:pos + 1]) % 2:
            errors.append("wrong parity")
        if pos + 1 < len(bits):
            errors.append("extra cells after parity")
    return counts, _waveform(bits)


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
