"""Trailheads: a strict decoder written from SPEC.md alone."""

WIRES = ["DATA"]
GAP = 1956
MAX_HALVES = 4 + 2 * (10 + 4 * 6 + 2)  # preamble and six possible anchors


def _runs(samples):
    """Yield maximal runs, skipping the entire initial low."""
    value = length = 0
    active = False
    for sample in samples:
        if not isinstance(sample, int) or sample not in (0, 1):
            raise ValueError("invalid DATA level")
        if sample != value:
            if active:
                yield value, length
            elif not length:
                raise ValueError("missing initial low")
            active = True
            value, length = sample, 0
        length += 1
    if active:
        yield value, length


def _readings(halves):
    if halves[:4] != [1, 1, 1, 0]:
        raise ValueError("invalid preamble")
    if len(halves) % 2:
        raise ValueError("incomplete Manchester pair or missing stop")
    bits = []
    for i in range(4, len(halves), 2):
        first, second = halves[i], halves[i + 1]
        if first == second:
            raise ValueError("invalid Manchester pair")
        bits.append(second)  # 10 -> 0, 01 -> 1

    if len(bits) < 10:
        raise ValueError("missing difference codes")
    codes = [2 * bits[i] + bits[i + 1] for i in range(0, 10, 2)]
    cuts = [i for i, code in enumerate(codes) if code == 3]
    if len(bits) != 10 + 4 * (1 + len(cuts)) + 2:
        raise ValueError("wrong frame length for cut count")
    if bits[-1] != 1:
        raise ValueError("wrong stop bit")
    if sum(bits[:-1]) % 2:
        raise ValueError("odd parity")

    readings = [0] * 6
    left = 0
    for number, right in enumerate(cuts + [5], start=1):
        # Each cut index is the inclusive right end of a stretch.
        pos = 10 + 4 * (number - 1)
        anchor = 0
        for bit in bits[pos:pos + 4]:
            anchor = 2 * anchor + bit
        if number % 2:
            readings[left] = anchor
            for i in range(left, right):
                readings[i + 1] = readings[i] + (codes[i] - 1)
        else:
            readings[right] = anchor
            for i in range(right - 1, left - 1, -1):
                readings[i] = readings[i + 1] - (codes[i] - 1)
        left = right + 1

    if any(x < 0 or x > 15 for x in readings):
        raise ValueError("reading outside 0..15")
    if any(abs(readings[i + 1] - readings[i]) < 2 for i in cuts):
        raise ValueError("unnecessary cut")
    return readings


def decode(samples):
    """Return (reading arrays, problems), discarding all frames on any error."""
    messages = []
    halves = []
    try:
        for value, length in _runs(samples):
            if value == 0 and length >= GAP:
                messages.append(_readings(halves))
                halves.clear()
            elif not halves:
                if value != 1 or not 290 <= length <= 310:
                    raise ValueError("invalid preamble high run")
                halves.extend([1, 1, 1])
            elif 94 <= length <= 106:
                halves.append(value)
            elif 192 <= length <= 208:
                halves.extend([value, value])
            else:
                raise ValueError(f"bad run timing ({length} samples) or short gap")
            if len(halves) > MAX_HALVES:
                raise ValueError("too many halves in frame")
        if halves:
            raise ValueError("missing or short final gap")
    except ValueError as error:
        return [], [f"frame {len(messages) + 1}: {error}"]
    except Exception:
        return [], ["invalid capture"]
    return messages, []
