"""g09: Even Halves. Samples have CLK in bit 0 and DATA in bit 1."""

NAME = "Even Halves"
WIRES = ["CLK", "DATA"]
IDLE = [0, 0]
RATE_TOL = 0.02
CORNERS = ["nominal", "fast", "slow"]


def payload_bits(msg):
    return 16


def _invert(word, a):
    return word ^ (0x10000 - (0x10000 >> a))


def _exchange(word, b):
    hi, lo = divmod(word, 256)
    change = (hi ^ lo) & (256 - (256 >> b))
    return ((hi ^ change) << 8) | (lo ^ change)


def _balance(word, fault=None):
    # Each stage is an involution for fixed length. Later hits can have
    # perfect weights and still be illegal.
    order = range(15, -1, -1) if fault == "last_inversion" else range(16)
    for a in order:
        middle = _invert(word, a)
        if middle.bit_count() == 8:
            break
    order = range(7, -1, -1) if fault == "last_exchange" else range(8)
    for b in order:
        body = _exchange(middle, b)
        if (body >> 8).bit_count() == 4:
            break
    return a, b, body


def messages(rng):
    # Extremes, repeated equal prefixes, longest inversion, two ambiguous
    # searches, longest exchange and an inversion spanning the byte boundary.
    words = [0, 65535, 0xAAAA, 0xFE00, 0x1234, 0x1F3F, 0x8000]
    # Both extremes use a=8. Cover 15 distinct inversion lengths and
    # all eight exchange lengths, varying which inversion length is absent.
    targets = [(2, 2), (6, 6), (14, 1), (12, 0)]
    targets.extend((a, None) for a in rng.sample([1, 4, 5, 7, 10, 11], 5))
    for target_a, target_b in targets:
        while True:
            word = rng.randrange(65536)
            a, b, _ = _balance(word)
            if a == target_a and (target_b is None or b == target_b):
                words.append(word)
                break
    rng.shuffle(words)
    return words


def _frame(word, fault=None):
    a, b, body = _balance(word, fault)
    source = f"{a:04b}{b:03b}"
    header = "".join("01" if c == "0" else "10" for c in source)
    if fault == "pair":
        header = header[0] * 2 + header[2:]
    if fault == "no_exchange":
        body = _invert(word, a)
    return header + f"{body:016b}"


def _schedule(frames):
    """List (nominal sample, new two-wire state) and exclusive end."""
    t = 2000  # idle padding
    edges = []
    data = 0
    for bits in frames:
        for bit in bits:
            new = int(bit) << 1
            if new != data:
                data = new
                edges.append((t, data))
            edges.append((t + 50, data | 1))
            edges.append((t + 150, data))
            t += 200
        if data:
            data = 0
            edges.append((t, data))
        t += 2000
    return edges, t


def _send(msgs, rng, corner=None, fault=None):
    edges, end = _schedule(_frame(word, fault) for word in msgs)
    scale = (rng.randint(9800, 10200) if corner is None else
             {"nominal": 10000, "fast": 9800, "slow": 10200}[corner])
    out = []
    level = 0
    # Treat capture end as a virtual edge. At corners alternate early
    # and late edges to exercise the full four-sample interval error.
    for i, (t, new) in enumerate(edges + [(end, 0)]):
        if corner is None:
            jitter = rng.randint(-2, 2)
        elif corner == "nominal":
            jitter = 0
        else:
            jitter = 2 if (i % 2 == 0) == (corner == "fast") else -2
        when = (t * scale + 5000) // 10000 + jitter
        out.extend([level] * (when - len(out)))
        level = new
    return out


def encode(msgs, rng, corner=None):
    return _send(msgs, rng, corner)


def _broken(kind):
    def sender(msgs, rng):
        return _send(msgs, rng, fault=kind)
    return sender


BROKEN = {
    "last_balancing_inversion": _broken("last_inversion"),
    "last_balancing_exchange": _broken("last_exchange"),
    "repeat_instead_of_complement": _broken("pair"),
    "advertise_but_skip_exchange": _broken("no_exchange"),
}


def _recover(bits):
    if any(bits[i] == bits[i + 1] for i in range(0, 14, 2)):
        return None
    a = int(bits[:8:2], 2)
    b = int(bits[8:14:2], 2)
    if bits[14:22].count("1") != 4 or bits[22:].count("1") != 4:
        return None
    word = _invert(_exchange(int(bits[14:], 2), b), a)
    return word if _frame(word) == bits else None


def decode(samples):
    """Validate the entire capture before releasing any words."""
    if not samples:
        return [], []
    if samples[0] != 0:
        return [], ["missing initial idle"]
    actual = []
    bits = []
    prev = 0
    for t, state in enumerate(samples):
        if not isinstance(state, int) or not 0 <= state <= 3:
            return [], ["invalid sample"]
        if state != prev:
            if actual and t - actual[-1][0] < 45:
                return [], ["edges too close"]
            if not (prev & 1) and state & 1:
                bits.append(str(state >> 1))
            actual.append((t, state))
            prev = state
    if not actual:
        return [], []
    if not bits or len(bits) % 30:
        return [], ["incomplete frame"]
    frames = ["".join(bits[i:i + 30]) for i in range(0, len(bits), 30)]
    expected, end = _schedule(frames)
    if len(actual) != len(expected):
        return [], ["missing or extra edge"]
    last_t = last_nominal = None
    for (t, level), (nominal, want) in zip(actual, expected):
        if level != want:
            return [], [f"unexpected edge at {t}"]
        if last_t is not None:
            d = nominal - last_nominal
            if abs(t - last_t - d) > d // 50 + 4:
                return [], [f"edge timing at {t}"]
        last_t, last_nominal = t, nominal
    d = end - last_nominal
    if len(samples) - last_t < d - d // 50 - 4:
        return [], ["short final idle"]
    words = []
    for bits in frames:
        word = _recover(bits)
        if word is None:
            return [], ["bad pair, weight or prefix choice"]
        words.append(word)
    return words, []
