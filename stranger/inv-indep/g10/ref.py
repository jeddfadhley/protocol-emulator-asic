"""g10: Patch Panel. Each sample is the level of the single DATA wire."""

NAME = "Patch Panel"
WIRES = ["DATA"]
IDLE = [1]
RATE_TOL = 0.02
CORNERS = ["nominal", "fast", "slow"]


def payload_bits(msg):
    return 7 + 4 * 4  # 105 matchings, four independent settings


def messages(rng):
    # Adjacent pairs, four open at once, reverse closings, and mixed
    # closings. Include uniform settings and every nibble value.
    cases = [
        ("00112233", [0] * 4),
        ("00112233", [15] * 4),
        ("01230123", [0, 1, 2, 3]),
        ("01233210", [4, 5, 6, 7]),
        ("01023231", [8, 9, 10, 11]),
        ("01123032", [12, 13, 14, 15]),
        ("01213032", [13, 2, 9, 7]),
        ("01232310", [9] * 4),
    ]
    result = []
    for labels, settings in cases:
        result.append([[labels.index(str(i)), labels.rindex(str(i)), s]
                       for i, s in enumerate(settings)])
    while len(result) < 16:
        sockets = list(range(8))
        rng.shuffle(sockets)
        cables = [sorted(sockets[i:i + 2]) + [rng.randrange(16)]
                  for i in range(0, 8, 2)]
        result.append(sorted(cables))
    rng.shuffle(result)
    return result


def _frame(cables, fault=None):
    records = [0] * 8
    for label, (a, b, setting) in enumerate(cables):
        if fault == "labels":
            # Number from one modulo four, preserving all multiplicities.
            label = (label + 1) % 4
        records[a] = 4 * label + setting // 4
        if fault == "stale" and label == 3:
            label = 2
        records[b] = 4 * label + setting % 4

    bits = []
    for i in range(0, 8, 2):
        byte = records[i] | (records[i + 1] << 4)
        bits.append(0)
        bits.extend((byte >> j) & 1 for j in range(8))
        bits.append(1)
        if fault == "two_stops":
            bits.append(1)
    bits.extend([1] * (9 if fault == "short_gap" else 10))
    return bits


def _send(msgs, rng, corner=None, fault=None):
    scale = (rng.randint(9800, 10200) if corner is None else
             {"nominal": 10000, "fast": 9800, "slow": 10200}[corner])
    out = []
    level = 1
    t = 2000  # initial high padding
    edge = 0

    def emit_until(t):
        # Include the exclusive capture end as a virtual edge.
        if corner is None:
            jitter = rng.randint(-2, 2)
        elif corner == "nominal":
            jitter = 0
        else:
            jitter = 2 if (edge % 2 == 0) == (corner == "fast") else -2
        when = (t * scale + 5000) // 10000 + jitter
        out.extend([level] * (when - len(out)))

    for cables in msgs:
        for bit in _frame(cables, fault):
            if bit != level:
                emit_until(t)
                edge += 1
                level = bit
            t += 200
    emit_until(t)
    return out


def encode(msgs, rng, corner=None):
    return _send(msgs, rng, corner)


def _broken(kind):
    def sender(msgs, rng):
        return _send(msgs, rng, fault=kind)
    return sender


BROKEN = {
    "labels_from_one": _broken("labels"),
    "stale_label_at_mate": _broken("stale"),
    "two_stop_bits": _broken("two_stops"),
    "stop_counted_in_gap": _broken("short_gap"),
}


def _recover(bits):
    if bits[40:] != [1] * 10:
        return None
    cables = []
    for j in range(4):
        start = 10 * j
        if bits[start] or not bits[start + 9]:
            return None
        for n in range(2):
            pos = start + 1 + 4 * n
            socket = 2 * j + n
            half = bits[pos] + 2 * bits[pos + 1]
            label = bits[pos + 2] + 2 * bits[pos + 3]
            if label == len(cables):
                cables.append([socket, None, 4 * half])
            elif label > len(cables) or cables[label][1] is not None:
                return None
            else:
                cables[label][1] = socket
                cables[label][2] += half
    if len(cables) != 4 or any(b is None for a, b, s in cables):
        return None
    return cables


def decode(samples):
    """Expand complete runs globally, including runs spanning the gap."""
    if not samples:
        return [], []
    if samples[0] != 1:
        return [], ["missing initial high"]
    level = 1
    start = None
    bits = []
    for t, sample in enumerate(samples):
        if not isinstance(sample, int) or sample not in (0, 1):
            return [], ["invalid sample"]
        if sample == level:
            continue
        if start is not None:
            length = t - start
            k = (length + 100) // 200
            if not 1 <= k <= 19 or abs(length - 200 * k) > 4 * k + 4:
                return [], [f"invalid run at {start}"]
            bits.extend([level] * k)
        start = t
        level = int(sample)
    if start is None:
        return [], []
    if not level:
        return [], ["capture ends low"]
    k = 50 - len(bits) % 50
    if k > 19 or len(samples) - start < 196 * k - 4:
        return [], ["incomplete last frame or short idle"]
    bits.extend([1] * k)
    result = []
    for i in range(0, len(bits), 50):
        cables = _recover(bits[i:i + 50])
        if cables is None:
            return [], [f"bad framing or cable labels in frame {i // 50}"]
        result.append(cables)
    return result, []
