"""g03 Shingle Ring. Sample bit 0 is LEFT, bit 1 is RIGHT."""

NAME = "Shingle Ring"
WIRES = ["LEFT", "RIGHT"]
IDLE = [1, 1]
RATE_TOL = 0.02
CORNERS = ["nominal", "fast", "slow"]

PERIOD = 7300  # shortest nominal frame including the idle gap, in samples
MAX_EDGES = 20  # per wire per frame


def messages(rng):
    # Exercise each nibble in each position exactly once, including long
    # constant runs, rapid toggles and one-hot data in both directions.
    rows = [[0] * 4, [15] * 4, [5] * 4, [10] * 4,
            [1, 2, 4, 8], [8, 4, 2, 1]]
    columns = []
    for used in zip(*rows):
        free = [v for v in range(16) if v not in used]
        rng.shuffle(free)
        columns.append(free)
    rows.extend(list(row) for row in zip(*columns))
    rng.shuffle(rows)
    return rows


def payload_bits(msg):
    return 16


def _frame(msg, fault):
    """Return (nominal offset, wire) for each transition."""
    edges = []
    for i in range(4):
        if i == 3 and fault == "open_ring":
            break
        wire = i % 2
        start = 1100 * i
        if wire and fault == "right_half_bit_late":
            start += 100
        if i >= 2 and fault == "no_lane_gap":
            start -= 200
        second = msg[(i + 1) % 4]
        if i == 3 and fault == "inverted_wrap":
            second ^= 15
        byte = msg[i] | (second << 4)
        edges.extend(_character(byte, start, wire))
    return sorted(edges)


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
          ("inverted_wrap", "right_half_bit_late", "no_lane_gap", "open_ring")}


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
    chars = [0] * 4
    for wire, times in enumerate(lanes):
        cells = _cells(times, 21, 1100 * wire, points)
        if cells[10] != 1:
            raise ValueError("missing high cell between lane characters")
        chars[wire] = _byte(cells, 0)
        chars[wire + 2] = _byte(cells, 11)
    msg = [c & 15 for c in chars]
    for i, c in enumerate(chars):
        if c >> 4 != msg[(i + 1) % 4]:
            raise ValueError("nibble mismatch after character %d" % i)
    return msg, sorted(points)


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
            if prev ^ state == 3:
                raise ValueError("simultaneous edges")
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
