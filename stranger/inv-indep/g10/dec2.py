"""g10: Patch Panel, decoded from SPEC.md alone."""

WIRES = ["DATA"]


class _Invalid(Exception):
    pass


def _runs(samples):
    """Yield (level, length, is_final), starting at the first falling edge."""
    level = 1
    start = None
    for t, sample in enumerate(samples):
        if not isinstance(sample, int) or sample not in (0, 1):
            raise _Invalid(f"sample {t} outside 0..1")
        if sample == level:
            continue
        if t == 0:
            raise _Invalid("missing initial high sample")
        if start is not None:
            yield level, t - start, False
        start, level = t, sample
    if start is not None:
        yield level, len(samples) - start, True


def _message(bits):
    for start in range(0, 40, 10):
        if bits[start] != 0:
            raise _Invalid(f"wrong start bit at slot {start}")
        if bits[start + 9] != 1:
            raise _Invalid(f"wrong stop bit at slot {start + 9}")
    if not all(bits[40:50]):
        raise _Invalid("low bit in frame gap")

    cables = []
    for socket in range(8):
        char, half = divmod(socket, 2)
        pos = 10 * char + 1 + 4 * half
        h = bits[pos] + 2 * bits[pos + 1]
        label = bits[pos + 2] + 2 * bits[pos + 3]
        if label == len(cables):
            cables.append([socket, None, 4 * h])
        elif label > len(cables):
            raise _Invalid(f"out-of-order new label at socket {socket}")
        elif cables[label][1] is not None:
            raise _Invalid(f"third occurrence of label {label}")
        else:
            cables[label][1] = socket
            cables[label][2] += h
    if len(cables) != 4 or any(b is None for a, b, s in cables):
        raise _Invalid("each label must occur twice")
    return cables


def _decode(samples):
    messages = []
    bits = []
    for level, length, final in _runs(samples):
        if final:
            if level != 1:
                raise _Invalid("capture ends low")
            k = 50 - len(bits)
            if not 1 <= k <= 19:
                raise _Invalid("partial final frame")
            if length < 196 * k - 4:
                raise _Invalid("short final high run")
        else:
            # Every allowed window is within 4*19 + 4 = 80 samples
            # of its center, so only the nearest multiple can match.
            k = (length + 100) // 200
            if not (1 <= k <= 19 and 196 * k - 4 <= length <= 204 * k + 4):
                raise _Invalid(f"unmatched run of {length} samples")
        bits.extend([level] * k)
        if len(bits) >= 50:
            messages.append(_message(bits[:50]))
            del bits[:50]
    return messages


def decode(samples):
    """Return all cable arrays in order, or discard on the first error."""
    try:
        return _decode(samples), []
    except _Invalid as error:
        return [], [str(error)]
    except Exception:
        return [], ["unreadable sample input"]
