"""g04 Threaded Scan. Sample bit 0 is DATA."""

from itertools import permutations

NAME = "Threaded Scan"
WIRES = ["DATA"]
IDLE = [1]
RATE_TOL = 0.02
CORNERS = ["nominal", "fast", "slow"]

PERIOD = 12000  # shortest nominal frame including the idle gap, in samples
MAX_EDGES = 50  # per wire per frame


def messages(rng):
    # Cover all six directed cycles. Rotate some to vary the head without
    # changing the successor table. Use 16 different visit orders per test.
    cycles = [(0,) + tail for tail in permutations((1, 2, 3))]
    orders = list(cycles)
    for head in (1, 2, 3):
        for cycle in rng.sample(cycles, 3):
            j = cycle.index(head)
            orders.append(cycle[j:] + cycle[:j])
    orders.append(rng.choice([p for p in permutations(range(4)) if p not in orders]))
    rng.shuffle(orders)
    patterns = [[0] * 4, [63] * 4, [0, 63, 0, 63], [21, 42, 21, 42],
                [1, 2, 4, 8], [16, 32, 31, 63], [0, 0, 0, 63]]
    rows = []
    for i, order in enumerate(orders):
        values = patterns[i] if i < len(patterns) else [rng.randrange(64) for _ in order]
        rows.append([[station, v] for station, v in zip(order, values)])
    rng.shuffle(rows)
    return rows


def payload_bits(msg):
    return 32  # four 2-bit IDs and four 6-bit readings, counting all fields


def _frame(msg, fault):
    """Return (nominal offset, wire) for each transition."""
    checksum = 63 if fault == "inverted_xor" else 0
    records = [0] * 4
    for i, (station, value) in enumerate(msg):
        checksum ^= value
        link = (i + 1) % 4
        if fault == "two_rings":
            link = i ^ 1
        if fault == "skip_head" and i == 3:
            link = 1
        records[station] = (value << 2) | msg[link][0]
    header = (checksum << 2) | msg[0][0]
    stride = 2200 if fault == "two_stops" else 2000
    edges = []
    for i, byte in enumerate([header] + records):
        edges.extend(_character(byte, stride * i, 0))
    return edges


def _character(byte, start, wire):
    # Bit 0 of the shift register is the start, bit 9 the stop.
    word = (byte << 1) | (1 << 9)
    prev = 1
    for i in range(10):
        bit = (word >> i) & 1
        if bit != prev:
            yield start + 200 * i, wire
        prev = bit


def _send(msgs, rng, corner, fault=None):
    # Keep exact millionths of a sample until choosing an integer edge.
    unit = 1_000_000
    if corner is None:
        scale = rng.randint(980000, 1020000)
        origin = rng.randint(1200, 3200) * unit
    else:
        scale = {"nominal": unit, "fast": 980000, "slow": 1020000}[corner]
        origin = 2000 * unit
    samples = []
    state = (1 << len(WIRES)) - 1
    for i, msg in enumerate(msgs):
        if i and corner is None:
            origin += rng.randint(0, 2000) * scale
        for j, (offset, wire) in enumerate(_frame(msg, fault)):
            ideal = origin + offset * scale
            if corner is None:
                # Choose among all integers within two ticks, no extra rounding.
                t = rng.randint((ideal + unit - 1) // unit - 2, ideal // unit + 2)
            else:
                # All ideal times at the three corners are integral.
                sign = {"nominal": 0, "fast": -1, "slow": 1}[corner]
                t = ideal // unit + sign * (2 if j % 2 else -2)
            samples.extend([state] * (t - len(samples)))
            state ^= 1 << wire
        origin += PERIOD * scale
    end = (origin + unit - 1) // unit
    samples.extend([state] * (end - len(samples)))
    return samples


def encode(msgs, rng, corner=None):
    return _send(msgs, rng, corner)


def _broken(fault):
    def send(msgs, rng):
        return _send(msgs, rng, "nominal", fault)
    return send


BROKEN = {name: _broken(name) for name in
          ("inverted_xor", "two_rings", "skip_head", "two_stops")}


def _cells(times, count, first, points):
    """Recover cell levels and collect (local nominal time, observed time)."""
    if not times or len(times) % 2:
        raise ValueError("missing start or no return to idle")
    cells = []
    level = 1
    for i, t in enumerate(times):
        if i:
            step = (t - times[i - 1] + 100) // 200
            if step == 0 or len(cells) + step >= count:
                raise ValueError("edge off the character grid")
            cells.extend([level] * step)
        points.append((first + 200 * len(cells), t))
        level ^= 1
    cells.extend([level] * (count - len(cells)))
    return cells


def _byte(cells, start):
    if cells[start] != 0 or cells[start + 9] != 1:
        raise ValueError("bad start or stop")
    return sum(cells[start + 1 + i] << i for i in range(8))


def _read_frame(lanes):
    points = []
    cells = _cells(lanes[0], 50, 0, points)
    header = _byte(cells, 0)
    records = [_byte(cells, 10 * i) for i in range(1, 5)]
    head = station = header & 3
    check = header >> 2
    visited = set()
    msg = []
    for _ in range(4):
        if station in visited:
            raise ValueError("station repeated before fourth link")
        visited.add(station)
        value = records[station] >> 2
        msg.append([station, value])
        check ^= value
        station = records[station] & 3
    if station != head:
        raise ValueError("last link misses head")
    if check:
        raise ValueError("reading XOR mismatch")
    return msg, points


def _timing(frames, end):
    # Each pair in one frame gives a lower bound on scale. Keep the
    # maximum as an exact fraction p/q. All remaining bounds are upper
    # bounds, so no larger scale can rescue a failure at this one.
    p, q = 98, 100
    for points in frames:
        for j, (x, t) in enumerate(points):
            for i in range(j):
                y, r = points[i]
                if (t - r - 4) * q > (x - y) * p:
                    p, q = t - r - 4, x - y
                    if 100 * p > 102 * q:
                        raise ValueError("duration scale exceeds 1.02")

    # Earliest feasible frame starts, multiplied by q. Subsequent
    # frames may wait longer but may never borrow from the idle gap.
    earliest = None
    for points in frames:
        start = max((t - 2) * q - x * p for x, t in points)
        if earliest is not None:
            start = max(start, earliest)
        if any(start + x * p > (t + 2) * q for x, t in points):
            raise ValueError("inconsistent timing or short idle gap")
        earliest = start + PERIOD * p
    if earliest is not None and end * q < earliest:
        raise ValueError("cut off before end of required idle")


def decode(samples):
    """Return all messages on success, or one fatal error and no messages."""
    msgs, frames = [], []
    lanes = [[] for _ in WIRES]
    idle = prev = (1 << len(WIRES)) - 1
    last = None
    end = 0
    try:
        for t, state in enumerate(samples):
            end = t + 1
            if not isinstance(state, int) or not 0 <= state <= idle:
                raise ValueError("invalid sample")
            if state == prev:
                continue
            if last is not None and t - last >= 2000:
                msg, points = _read_frame(lanes)
                msgs.append(msg)
                frames.append(points)
                lanes = [[] for _ in WIRES]
            for k, times in enumerate(lanes):
                if (prev ^ state) & (1 << k):
                    times.append(t)
                    if len(times) > MAX_EDGES:
                        raise ValueError("too many edges on one wire")
            prev, last = state, t
        if last is not None:
            msg, points = _read_frame(lanes)
            msgs.append(msg)
            frames.append(points)
        _timing(frames, end)
    except (TypeError, ValueError) as error:
        return [], [str(error)]
    return msgs, []
