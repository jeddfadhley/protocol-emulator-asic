"""g03: strict Shingle Ring decoder, from SPEC.md alone."""

WIRES = ["LEFT", "RIGHT"]
PERIOD = 7300


class _Invalid(Exception):
    """One fatal capture error."""


def _groups(samples):
    """Split on gaps in the merged edge stream, then keep times per wire."""
    previous = 3
    last_edge = None
    group = ([], [])
    for t, sample in enumerate(samples):
        if type(sample) is not int or not 0 <= sample <= 3:
            raise _Invalid(f"invalid sample at tick {t}")
        if sample == previous:
            continue
        changed = previous ^ sample
        if changed == 3:
            raise _Invalid(f"simultaneous edges at tick {t}")
        if last_edge is not None and t - last_edge >= 2000:
            yield group
            group = ([], [])
        times = group[changed - 1]  # masks 1 and 2 select LEFT and RIGHT
        if len(times) == 21:
            raise _Invalid(f"too many edges at tick {t}")
        times.append(t)
        last_edge = t
        previous = sample
    if last_edge is not None:
        yield group


def _characters(times, wire, edges):
    """Expand each run into cells, recording (nominal, observed) edge times."""
    if not times:
        raise _Invalid(f"missing {WIRES[wire]} edges")
    cells = []
    level = 1
    previous = None
    for t in times:
        if previous is not None:
            advance = (t - previous + 100) // 200
            if advance == 0 or len(cells) + advance > 20:
                raise _Invalid(f"bad edge spacing or extra edge at tick {t}")
            cells.extend([level] * advance)
        edges.append((1100 * wire + 200 * len(cells), t))
        level ^= 1
        previous = t

    if level != 1:
        raise _Invalid(f"incomplete frame: {WIRES[wire]} ends low")
    cells.extend([level] * (21 - len(cells)))
    if cells[10] != 1:
        raise _Invalid(f"bad idle cell on {WIRES[wire]}")

    result = []
    for start in (0, 11):
        if cells[start] != 0 or cells[start + 9] != 1:
            raise _Invalid(f"bad start or stop on {WIRES[wire]} at cell {start}")
        result.append(sum(cells[start + 1 + bit] << bit for bit in range(8)))
    return result


def _frame(group):
    edges = []
    ab, cd = _characters(group[0], 0, edges)
    bc, da = _characters(group[1], 1, edges)
    words = [ab, bc, cd, da]
    message = [word & 15 for word in words]
    for i, word in enumerate(words):
        if word >> 4 != message[(i + 1) % 4]:
            raise _Invalid(f"nibble check failed at character {i}")
    # Distinct nominal positions, including across wires (half-cell offset).
    edges.sort()
    return message, edges


def _check_timing(frames, length):
    # Find the smallest possible common scale p/q. Each pair can spend
    # four ticks of relative jitter. Frames are sorted by nominal time.
    p, q = 49, 50
    for edges in frames:
        for i, (x2, t2) in enumerate(edges):
            for x1, t1 in edges[:i]:
                dt = t2 - t1 - 4
                dx = x2 - x1
                if dt * q > p * dx:
                    p, q = dt, dx
    if p * 50 > 51 * q:
        raise _Invalid("timing scale above 1.02")

    # Work in units of 1/q tick. Intersect all start intervals with the
    # previous period constraint. Even a negative first start is legal.
    end = None
    for edges in frames:
        centers = [t * q - p * x for x, t in edges]
        start = max(centers) - 2 * q
        if end is not None:
            start = max(start, end)
        if start > min(centers) + 2 * q:
            raise _Invalid("inconsistent edge timing or short inter-frame idle")
        end = start + PERIOD * p
    if end is not None and length * q < end:
        raise _Invalid("incomplete final period")


def decode(samples):
    """Return (messages, problems), discarding all messages on any error."""
    messages, frames = [], []
    try:
        length = len(samples)
        for group in _groups(samples):
            message, edges = _frame(group)
            messages.append(message)
            frames.append(edges)
        _check_timing(frames, length)
    except _Invalid as error:
        return [], [str(error)]
    except Exception:
        # The public interface must also tolerate unreadable sample inputs.
        return [], ["invalid sample sequence"]
    return messages, []
