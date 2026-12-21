"""g01: Pocket Argument. Reference sender and strict receiver."""

from fractions import Fraction

NAME = "Pocket Argument"
WIRES = ["CLK", "DATA"]
IDLE = [0, 0]
RATE_TOL = 0.02
CORNERS = ["nominal", "fast", "slow"]


def messages(rng):
    """Cover all arguments, all opcode weights and both ends of the scan."""
    pairs = [(0, 0), (255, 15), (255, 6), (1, 8), (128, 1),
             (15, 10), (240, 5), (215, 11)]
    remaining = sorted(set(range(16)) - {a for _, a in pairs})
    rng.shuffle(remaining)
    for weight in (2, 3, 5, 6, 7):
        op = sum(1 << i for i in rng.sample(range(8), weight))
        pairs.append((op, remaining.pop()))
    pairs.extend((rng.randrange(256), a) for a in remaining)
    rng.shuffle(pairs)
    return [{"opcode": op, "argument": arg} for op, arg in pairs]


def payload_bits(msg):
    return 12


def _cells(msg, fault):
    arg = [(msg["argument"] >> i) & 1 for i in (3, 2, 1, 0)]
    bits = []
    j = 0
    for shift in range(7, -1, -1):
        bit = (msg["opcode"] >> shift) & 1
        bits.append(bit)
        if bit:
            # A faulty wrap outputs the inverted first bit on the fifth slot.
            bits.append(arg[j % 4] ^ int(fault == "wrap" and j == 4))
            j += 1
    bits.extend(arg[j:])
    bits.append((sum(bits) & 1) ^ int(fault == "odd"))
    if fault == "stop":
        bits.append(0)
    return bits


def _edges(bits, rise=50):
    edges = []
    data = 0
    for i, bit in enumerate(bits):
        t = i * 200
        if bit != data:
            data = bit
            edges.append((t, data << 1))
        edges.append((t + rise, (data << 1) | 1))
        edges.append((t + 150, data << 1))
    if data:
        edges.append((len(bits) * 200, 0))
    return edges


def _waveform(msg, fault):
    bits = _cells(msg, fault)
    return _edges(bits, 100 if fault == "phase" else 50), 200 * len(bits)


def _render(msgs, rng, corner=None, fault=None):
    # Keep absolute ideal positions in ten-thousandths of a tick. Round
    # only when choosing the observed index of an individual edge.
    unit = 10_000
    if corner is None:
        rate = rng.randint(9800, 10200)
    else:
        rate = {"nominal": unit, "fast": 9800, "slow": 10200}[corner]
    start = 1200 * unit
    samples = []
    level = 0
    for msg in msgs:
        edges, duration = _waveform(msg, fault)
        for i, (offset, new_level) in enumerate(edges):
            ideal = start + offset * rate
            floor, rem = divmod(ideal, unit)
            if corner is None:
                tick = rng.randint(floor + bool(rem) - 2, floor + 2)
            elif corner == "nominal":
                tick = floor
            else:
                # Opposite extremes on adjacent edges exercise both bounds.
                tick = floor + (2 if (i % 2 == 0) == (corner == "fast") else -2)
            samples.extend([level] * (tick - len(samples)))
            level = new_level
        start += (duration + 2000) * rate
        if corner is None:
            start += rng.randint(0, 500) * unit
    samples.extend([0] * ((start + unit - 1) // unit - len(samples)))
    return samples


def encode(msgs, rng, corner=None):
    """Return one 50 MHz capture, including the last idle."""
    return _render(msgs, rng, corner)


BROKEN = {
    "inverted_first_replay": lambda msgs, rng: _render(msgs, rng, fault="wrap"),
    "clocked_stop_bit": lambda msgs, rng: _render(msgs, rng, fault="stop"),
    "odd_parity": lambda msgs, rng: _render(msgs, rng, fault="odd"),
    "late_clock_rise": lambda msgs, rng: _render(msgs, rng, fault="phase"),
}


class _Timing:
    """Intersect exact constraints on one rate shared by all bursts."""

    def __init__(self):
        self.low = Fraction(98, 100)
        self.high = Fraction(102, 100)

    def burst(self, edges, nominal):
        for i, (tick, _) in enumerate(edges):
            for j in range(i):
                d = tick - edges[j][0]
                n = nominal[i] - nominal[j]
                self.low = max(self.low, Fraction(d - 4, n))
                self.high = min(self.high, Fraction(d + 4, n))
                if self.low > self.high:
                    raise ValueError(f"inconsistent edge timing at tick {tick}")

    def gap(self, actual, minimum):
        self.high = min(self.high, Fraction(actual + 4, minimum))
        if self.low > self.high:
            raise ValueError("insufficient idle")


def _bursts(samples):
    edges = []
    prev = 0
    for tick, level in enumerate(samples):
        if not isinstance(level, int) or not 0 <= level <= 3:
            raise ValueError(f"invalid sample at tick {tick}")
        if level == prev:
            continue
        if tick == 0:
            raise ValueError("missing initial idle")
        if edges and prev == 0 and tick - edges[-1][0] >= 1000:
            yield edges
            edges = []
        edges.append((tick, level))
        if len(edges) > 52:
            raise ValueError("too many edges in burst")
        prev = level
    if edges:
        if prev:
            raise ValueError("capture ends before return to idle")
        yield edges


def _unpack(bits):
    if not 13 <= len(bits) <= 17:
        raise ValueError("wrong number of cells")
    # Keep parity out of the bit reader even on a truncated insertion.
    stream = iter(bits[:-1])
    opcode = slots = 0
    arg = []
    try:
        for _ in range(8):
            b = next(stream)
            opcode = 2 * opcode + b
            if b:
                a = next(stream)
                if slots < 4:
                    arg.append(a)
                elif a != arg[slots % 4]:
                    raise ValueError("argument replay mismatch")
                slots += 1
        while len(arg) < 4:
            arg.append(next(stream))
    except StopIteration:
        raise ValueError("missing opcode or argument bits") from None
    if next(stream, None) is not None:
        raise ValueError("extra cells")
    if sum(bits) & 1:
        raise ValueError("parity mismatch")
    argument = sum(a << (3 - i) for i, a in enumerate(arg))
    return {"opcode": opcode, "argument": argument}


def decode(samples):
    """Return all messages in order or discard the capture on first error."""
    timing = _Timing()
    out = []
    last = None
    try:
        for edges in _bursts(samples):
            # In a valid edge list the only changes leaving CLK high
            # are rising edges. Rebuilding catches all other changes.
            bits = [level >> 1 for _, level in edges if level & 1]
            msg = _unpack(bits)
            ideal = _edges(bits)
            if [s for _, s in edges] != [s for _, s in ideal]:
                raise ValueError("wrong CLK or DATA transitions")
            if last is not None:
                timing.gap(edges[0][0] - last, gap + (0 if bits[0] else 50))
            timing.burst(edges, [t for t, _ in ideal])
            last = edges[-1][0]
            gap = 2000 if bits[-1] else 2050
            out.append(msg)
        if last is not None:
            timing.gap(len(samples) - last, gap)
    except (ValueError, TypeError) as error:
        return [], [str(error)]
    return out, []
