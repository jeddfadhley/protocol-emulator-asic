"""g04: strict Threaded Scan decoder, from SPEC.md alone."""

WIRES = ["DATA"]
PERIOD = 12000


class _Invalid(Exception):
    """One fatal capture error."""


def _groups(samples):
    """Yield successive frame candidates as lists of transition times."""
    previous = 1
    times = []
    for t, sample in enumerate(samples):
        if type(sample) is not int or not 0 <= sample <= 1:
            raise _Invalid(f"invalid sample at tick {t}")
        if sample == previous:
            continue
        if times and t - times[-1] >= 2000:
            yield times
            times = []
        if len(times) == 50:
            raise _Invalid(f"too many edges at tick {t}")
        times.append(t)
        previous = sample
    if times:
        yield times


def _frame(times):
    edges = []
    cells = []
    level = 1
    previous = None
    for t in times:
        if previous is not None:
            advance = (t - previous + 100) // 200
            if advance == 0 or len(cells) + advance > 49:
                raise _Invalid(f"bad edge spacing or extra edge at tick {t}")
            cells.extend([level] * advance)
        edges.append((200 * len(cells), t))
        level ^= 1
        previous = t

    if level != 1:
        raise _Invalid("incomplete frame: DATA ends low")
    cells.extend([level] * (50 - len(cells)))
    words = []
    for start in range(0, 50, 10):
        if cells[start] != 0 or cells[start + 9] != 1:
            raise _Invalid(f"bad start or stop at cell {start}")
        words.append(sum(cells[start + 1 + bit] << bit for bit in range(8)))

    header, *records = words
    head = header & 3
    current = head
    visited = set()
    message = []
    check = 0
    for _ in range(4):
        if current in visited:
            raise _Invalid(f"repeated station {current}")
        visited.add(current)
        record = records[current]
        reading = record >> 2
        message.append([current, reading])
        check ^= reading
        current = record & 3
    if current != head:
        raise _Invalid("last link does not return to head")
    if check != header >> 2:
        raise _Invalid("reading XOR check failed")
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
        for times in _groups(samples):
            message, edges = _frame(times)
            messages.append(message)
            frames.append(edges)
        _check_timing(frames, length)
    except _Invalid as error:
        return [], [str(error)]
    except Exception:
        # The public interface must also tolerate unreadable sample inputs.
        return [], ["invalid sample sequence"]
    return messages, []
