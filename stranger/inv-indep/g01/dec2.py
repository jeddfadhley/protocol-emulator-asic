"""Pocket Argument (g01), decoded from SPEC.md.

Samples are CLK + 2*DATA at 50 MHz. Edge positions are sample indices.
"""

from fractions import Fraction

WIRES = ["CLK", "DATA"]

# At most 17 cells, each with two clock edges and at most one data
# transition, plus a possible final transition to idle.
_MAX_EDGES = 17 * 3 + 1


def _bursts(samples, problems):
    """Yield edges (tick, new state), exclusive gap end, next state or None."""
    edges = []
    previous = 0
    last_change = 0
    end = 0
    for end, state in enumerate(samples, 1):
        tick = end - 1
        if not isinstance(state, int) or not 0 <= state <= 3:
            state = -1
        if state == previous:
            continue
        if tick == 0:
            problems.append("missing initial idle")
        if previous == 0 and tick - last_change >= 1000:
            if edges:
                yield edges, tick, state
            edges = []
        # An unknown state spoils this burst. Resume diagnostics only at
        # the next split, without guessing either wire's level.
        if state == -1 and edges is not None:
            problems.append(f"tick {tick}: sample outside 0..3")
            edges = None
        # Retain one excess edge to mark overflow, even in dense noise.
        if edges is not None and len(edges) <= _MAX_EDGES:
            edges.append((tick, state))
        previous = state
        last_change = tick
    if edges:
        if previous:
            problems.append("truncation: missing return to idle")
        yield edges, end, None


def _nominal(bits):
    """Reconstruct transitions, omitting boundaries where DATA is unchanged."""
    data = 0
    for i, bit in enumerate(bits):
        t = 200 * i
        if data != 2 * bit:
            data = 2 * bit
            yield t, data
        yield t + 50, data + 1
        yield t + 150, data
    if data:
        yield 200 * len(bits), 0


def _message(bits, errors):
    pos = opcode = ones = 0
    argument = []
    for _ in range(8):
        if pos >= len(bits):
            errors.append("missing opcode cells (truncated burst)")
            return
        bit = bits[pos]
        pos += 1
        opcode = 2 * opcode + bit
        if bit:
            if pos >= len(bits):
                errors.append("missing inserted cell (truncated burst)")
                return
            if ones < 4:
                argument.append(bits[pos])
            elif bits[pos] != argument[ones % 4]:
                errors.append(f"replay mismatch at cell {pos}")
            ones += 1
            pos += 1

    expected = 9 + max(4, ones)
    if len(bits) != expected:
        issue = "missing cells (truncated burst)" if len(bits) < expected else "extra cells"
        errors.append(f"{issue}: expected {expected}, got {len(bits)}")
        return
    argument.extend(bits[pos:-1])
    if sum(bits) % 2:
        errors.append("failed parity")
    value = 0
    for bit in argument:
        value = 2 * value + bit
    return {"opcode": opcode, "argument": value}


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
    for edges, end, following in _bursts(samples, problems):
        start = edges[0][0]
        if len(edges) > _MAX_EDGES:
            problems.append(f"tick {start}: extra edges or cells")
            continue

        errors = []
        bits = []
        previous = 0
        for tick, state in edges:
            if (previous ^ state) == 3:
                errors.append(f"simultaneous changes at tick {tick}")
            if (state & 1) and not (previous & 1):
                bits.append(state >> 1)
            previous = state

        message = _message(bits, errors)
        expected = list(_nominal(bits))
        if [s for _, s in expected] != [s for _, s in edges]:
            errors.append("missing, extra or wrong edges")
        else:
            low, high = _rate_bounds([t for t, _ in edges], [t for t, _ in expected])
            lower, upper = max(lower, low), min(upper, high)

        if edges[-1][1] == 0:
            # A CLK fall into idle and a CLK rise out of idle each add
            # 50 silent ticks to the nominal edge-to-edge gap.
            n = 2000
            if edges[-2][1] == 1:
                n += 50
            if following == 1:
                n += 50
            gap = end - edges[-1][0]
            gaps.append((start, Fraction(gap + 4, n), following is None))
        problems.extend(f"tick {start}: {e}" for e in errors)
        if not errors:
            messages.append(message)

    for start, limit, final in gaps:
        upper = min(upper, limit)
        if limit < lower:
            issue = "truncation: short final idle" if final else "short interburst idle"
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
