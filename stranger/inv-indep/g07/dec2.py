"""Crosshatch: a strict decoder written from SPEC.md alone."""

WIRES = ["CLK", "DATA"]
GAP = 1956
DURATIONS = {50: (45, 55), 100: (94, 106)}
MAX_BITS = 8 + 16 + 1  # flags, at most one literal per pixel, parity


def _runs(samples):
    """Yield maximal combined-wire runs, skipping the entire initial idle."""
    value = length = 0
    active = False
    for sample in samples:
        if not isinstance(sample, int) or not 0 <= sample <= 3:
            raise ValueError("invalid sample value")
        if sample != value:
            if active:
                yield value, length
            elif not length:
                raise ValueError("missing initial idle")
            active = True
            value, length = sample, 0
        length += 1
    if active:
        yield value, length


def _frame_bits(block):
    bits = [value >> 1 for value, _ in block if value & 1]
    if not bits:
        raise ValueError("stray activity without CLK")
    if len(bits) > MAX_BITS:
        raise ValueError("extra bits")

    expected = []
    for bit in bits:
        low = bit << 1
        if expected and expected[-1][0] == low:
            # The previous cell's trailing margin joins this leading one.
            expected[-1] = (low, 100)
        else:
            expected.append((low, 50))
        expected.extend(((low + 1, 100), (low, 50)))

    if expected[0][0] == 0:
        expected.pop(0)
    if expected[-1][0] == 0:
        expected.pop()
    if len(block) != len(expected):
        raise ValueError("extra or missing runs in frame")
    for (level, length), (wanted, nominal) in zip(block, expected):
        if level != wanted:
            raise ValueError("wrong CLK or DATA level")
        minimum, maximum = DURATIONS[nominal]
        if not minimum <= length <= maximum:
            raise ValueError(f"bad timing for {nominal}-sample run ({length} samples)")
    return bits


def _tile(bits):
    if len(bits) < 9:
        raise ValueError("missing flags or parity")
    weights = (8, 4, 2, 1)
    rows = [i for i in range(4) if bits[i]]
    columns = [mask for mask, flag in zip(weights, bits[4:8]) if flag]
    tile = [0] * 4
    used_columns = 0
    pos = 8
    for row in rows:
        for mask in columns:
            fill_row = mask == columns[-1] and not tile[row]
            fill_column = row == rows[-1] and not (used_columns & mask)
            if fill_row or fill_column:
                pixel = 1
            else:
                if pos >= len(bits) - 1:
                    raise ValueError("missing literal or parity bit")
                pixel = bits[pos]
                pos += 1
            if pixel:
                tile[row] |= mask
                used_columns |= mask

    flags = [int(row != 0) for row in tile]
    flags.extend(int(any(row & mask for row in tile)) for mask in weights)
    if flags != bits[:8]:
        raise ValueError("mismatched row or column map")
    if pos != len(bits) - 1:
        raise ValueError("extra bits after tile")
    if sum(bits) % 2:
        raise ValueError("odd total parity")
    return tile


def decode(samples):
    """Return (tiles, problems), discarding the whole capture on any error."""
    messages = []
    block = []
    # A zero first bit starts with CLK high on the visible part of the
    # block (value 1). Its leading margin belongs to the preceding gap.
    spare_gap = None
    try:
        for value, length in _runs(samples):
            if value == 0 and length >= GAP:
                bits = _frame_bits(block)
                tile = _tile(bits)
                spare_gap = length - GAP - (49 if bits[-1] == 0 else 0)
                if spare_gap < 0:
                    raise ValueError("short gap after zero bit")
                messages.append(tile)
                block.clear()
            else:
                if not block and value == 1 and spare_gap is not None and spare_gap < 49:
                    raise ValueError("short gap before zero bit")
                block.append((value, length))
                if len(block) > 3 * MAX_BITS:
                    raise ValueError("too much activity in frame")
        if block:
            raise ValueError("missing or short final gap")
    except ValueError as error:
        return [], [f"frame {len(messages) + 1}: {error}"]
    except Exception:
        return [], ["invalid capture"]
    return messages, []
