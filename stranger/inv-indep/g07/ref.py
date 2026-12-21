"""g07 Crosshatch. Sample bit 0 is CLK, bit 1 is DATA."""
from itertools import groupby

NAME = "Crosshatch"
WIRES = ["CLK", "DATA"]
IDLE = [0, 0]
RATE_TOL = 0.02
CORNERS = ["nominal", "fast", "slow"]
WEIGHTS = (8, 4, 2, 1)


def messages(rng):
    """Cover extremes, sparse shapes, overlapping obligations and dense tiles."""
    def single_row(value):
        rows = [0] * 4
        rows[rng.randrange(4)] = value
        return rows

    column = rng.choice(WEIGHTS)
    sparse = rng.sample(WEIGHTS, 3) + [0]
    rng.shuffle(sparse)
    tiles = [
        [0] * 4, [15] * 4, single_row(rng.choice(WEIGHTS)),
        single_row(rng.choice((3, 5, 7, 10, 13, 15))),
        [column, 0, column, column],
        [8, 4, 2, 1], [1, 2, 4, 8], [10, 5, 10, 5],
        [2, 0, 12, 0], [8, 0, 0, 1], [15, 8, 8, 8],
        [1, 1, 1, 15], sparse,
    ]
    tiles.extend([rng.randrange(16) for _ in range(4)] for _ in range(3))
    rng.shuffle(tiles)
    return tiles


def payload_bits(msg):
    return 16


def _maps(tile):
    columns = tile[0] | tile[1] | tile[2] | tile[3]
    return [int(bool(row)) for row in tile] + [int(bool(columns & w)) for w in WEIGHTS]


def _bits(tile, fault=None):
    flags = _maps(tile)
    stream = flags.copy()
    covered = 0
    for r, row in enumerate(tile):
        if not row:
            continue
        started = False
        for c, w in enumerate(WEIGHTS):
            if not flags[4 + c]:
                continue
            row_due = not started and not any(flags[5 + c:])
            col_due = not (covered & w) and not any(flags[r + 1:4])
            pixel = int(bool(row & w))
            if not (row_due or col_due):
                stream.append(pixel)
            if pixel:
                started = True
                covered |= w

    if fault == "raster":
        stream = flags + [int(bool(row & w)) for row in tile for w in WEIGHTS]
    elif fault == "stale_column":
        # Cleared the rows, but failed to clear one column flag.
        stream = [0] * 7 + [1]
    stream.append((sum(stream) & 1) ^ int(fault == "odd"))
    return stream


def _cell_parts(bits, early_fall=False):
    high = 50 if early_fall else 100
    for b in bits:
        yield 2 * b, 50
        yield 2 * b + 1, high
        yield 2 * b, 150 - high


def _merge(parts):
    for value, run in groupby(parts, key=lambda part: part[0]):
        yield value, sum(n for _, n in run)


def _send(msgs, rng, corner, fault=None):
    def gap():
        return 2000 + (rng.randint(0, 2000) if corner is None else 0)

    def parts():
        yield 0, gap()
        for tile in msgs:
            yield from _cell_parts(_bits(tile, fault), fault == "early_fall")
            yield 0, gap()

    # Scale absolute times, then jitter only real edges and the capture end.
    if corner is None:
        rate = rng.uniform(1 - RATE_TOL, 1 + RATE_TOL)
    else:
        rate = {"nominal": 1, "fast": 1 - RATE_TOL, "slow": 1 + RATE_TOL}[corner]
    out = []
    t = 0
    for i, (value, length) in enumerate(_merge(parts())):
        t += length
        if corner is None:
            jitter = rng.randint(-2, 2)
        else:
            jitter = {"nominal": 0, "fast": 2, "slow": -2}[corner] * (-1 if i % 2 else 1)
        end = round(t * rate) + jitter
        out.extend([value] * (end - len(out)))
    return out


def encode(msgs, rng, corner=None):
    return _send(msgs, rng, corner)


BROKEN = {
    name: (lambda msgs, rng, fault=name: _send(msgs, rng, None, fault))
    for name in ("odd", "raster", "stale_column", "early_fall")
}


def _tile(bits):
    if not 9 <= len(bits) <= 25:
        raise ValueError("invalid cell count")
    active = [i for i in range(4) if bits[i]]
    columns = [w for w, b in zip(WEIGHTS, bits[4:8]) if b]
    tile = [0] * 4
    pos = 8
    for r in active:
        for w in columns:
            if ((w == columns[-1] and tile[r] == 0)
                    or (r == active[-1] and not any(v & w for v in tile))):
                pixel = 1
            else:
                if pos >= len(bits) - 1:
                    raise ValueError("missing literal or parity")
                pixel = bits[pos]
                pos += 1
            if pixel:
                tile[r] |= w
    if pos != len(bits) - 1:
        raise ValueError("extra cells")
    if _maps(tile) != bits[:8]:
        raise ValueError("inconsistent maps")
    if sum(bits) % 2:
        raise ValueError("odd parity")
    return tile


def _read_block(block, before, after, previous_zero):
    bits = [v >> 1 for v, n in block if v & 1]
    if not bits:
        raise ValueError("no clock")
    if previous_zero is not None and before < 1956 + 49 * (previous_zero + (bits[0] == 0)):
        raise ValueError("short interframe idle")
    if after < 1956 + 49 * (bits[-1] == 0):
        raise ValueError("short trailing idle")
    expected = list(_merge(_cell_parts(bits)))
    if expected[0][0] == 0:
        expected.pop(0)
    if expected[-1][0] == 0:
        expected.pop()
    if len(expected) != len(block):
        raise ValueError("wrong number of transitions")
    for (v, n), (level, nominal) in zip(block, expected):
        if v != level:
            raise ValueError("unexpected wire state")
        if abs(n - nominal) > {50: 5, 100: 6}[nominal]:
            raise ValueError("bad cell timing")
    return _tile(bits), bits[-1] == 0


def decode(samples):
    """Fail on the first error. The trailer of one frame is the next lead-in."""
    try:
        runs = groupby(samples)
        first = next(runs, None)
        if first is None:
            return [], []
        if first[0] != 0:
            return [], ["missing initial idle"]
        before = sum(1 for _ in first[1])
        previous_zero = None
        block, tiles = [], []
        for value, run in runs:
            if not isinstance(value, int) or not 0 <= value <= 3:
                return [], ["invalid sample"]
            n = sum(1 for _ in run)
            if value == 0 and n >= 1956:
                tile, previous_zero = _read_block(block, before, n, previous_zero)
                tiles.append(tile)
                block = []
                before = n
            else:
                block.append((value, n))
                if len(block) > 75:
                    return [], ["too many transitions"]
        if block:
            return [], ["missing final idle"]
        return tiles, []
    except (ValueError, TypeError) as exc:
        return [], [str(exc)]
