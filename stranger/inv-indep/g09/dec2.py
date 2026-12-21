"""g09: Even Halves, decoded from SPEC.md alone."""

WIRES = ["CLK", "DATA"]


class _Invalid(Exception):
    pass


def _edges(samples):
    """Yield the index and resulting two-wire state for every edge."""
    previous = 0
    for t, state in enumerate(samples):
        if not isinstance(state, int) or not 0 <= state <= 3:
            raise _Invalid(f"sample {t} outside 0..3")
        if state == previous:
            continue
        if t == 0:
            raise _Invalid("missing initial idle sample")
        if state ^ previous == 3:
            raise _Invalid(f"simultaneous CLK and DATA changes at sample {t}")
        yield t, state
        previous = state


def _integer(bits):
    value = 0
    for bit in bits:
        value = (value << 1) | bit
    return value


def _complement(bits, a):
    return [1 - bit for bit in bits[:a]] + bits[a:]


def _exchange(bits, b):
    high, low = bits[:8], bits[8:]
    return low[:b] + high[b:] + high[:b] + low[b:]


def _canonical(word):
    for a in range(16):
        balanced = _complement(word, a)
        if sum(balanced) == 8:
            break
    for b in range(8):
        body = _exchange(balanced, b)
        if sum(body[:8]) == sum(body[8:]) == 4:
            break
    header = []
    lengths = (a << 3) | b
    for shift in range(6, -1, -1):
        bit = (lengths >> shift) & 1
        header.extend((bit, 1 - bit))
    return header + body


def _word(bits):
    for i in range(0, 14, 2):
        if bits[i] == bits[i + 1]:
            raise _Invalid(f"illegal header pair at cell {i}")
    body = bits[14:]
    if sum(body[:8]) != 4 or sum(body[8:]) != 4:
        raise _Invalid("body byte weight differs from four")
    a = _integer(bits[:8:2])
    b = _integer(bits[8:14:2])
    word = _complement(_exchange(body, b), a)
    if _canonical(word) != bits:
        raise _Invalid("nonminimal balancing prefix")
    return _integer(word)


def _decode(samples):
    edges = _edges(samples)
    edge = next(edges, None)
    last_time = last_nominal = None

    def take(nominal, expected):
        """Match one edge, keeping both time origins across frame boundaries."""
        nonlocal edge, last_time, last_nominal
        if edge is None:
            raise _Invalid("incomplete frame or missing final edge")
        t, state = edge
        if state != expected:
            raise _Invalid(f"missing or extra edge at sample {t}")
        if last_time is not None:
            d = nominal - last_nominal
            if abs((t - last_time) - d) > d // 50 + 4:
                raise _Invalid(f"edge interval out of tolerance at sample {t}")
        last_time, last_nominal = t, nominal
        edge = next(edges, None)

    messages = []
    while edge is not None:
        start = 8000 * len(messages)
        bits = []
        data = 0
        for i in range(30):
            cell = start + 200 * i
            # From CLK low there can be just one DATA change before
            # the rise. Its presence determines the bit at that rise.
            if edge is not None and edge[1] == (data ^ 2):
                data ^= 2
                take(cell, data)
            take(cell + 50, data | 1)
            bits.append(data >> 1)
            take(cell + 150, data)
        if data:
            take(start + 6000, 0)
        messages.append(_word(bits))
        if edge is None and len(samples) - last_time < (1956 if data else 2005):
            raise _Invalid("short trailing idle")
    return messages


def decode(samples):
    """Return all words in order, or discard the capture on its first error."""
    try:
        return _decode(samples), []
    except _Invalid as error:
        return [], [str(error)]
    except Exception:
        return [], ["unreadable sample input"]
