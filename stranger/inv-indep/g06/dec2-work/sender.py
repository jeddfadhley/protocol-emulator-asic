"""Test sender for Common Read. Emit nominal (tick, wire mask to toggle)."""


def send(message, *, flip_a=False, flip_b=False, split=False, initial=0):
    a = [int(x) for x in format(message["a"], "07b")]
    b = [int(x) for x in format(message["b"], "03b")]
    s = message["s"]
    pa = (sum(a) + s + initial + flip_a) % 2
    pb = (sum(b) + (s ^ split) + initial + flip_b) % 2
    events = [(us * 50, 1) for us in range(0, 120, 6)]
    events.extend((us * 50, 2) for us in range(1, 120, 10))
    # Chronological reads, as distinct from the two bit rows.
    reads = [(12, a[0]), (21, b[0]), (24, a[1]), (36, a[2]), (41, b[1]),
             (48, a[3]), (60, s), (72, a[4]), (81, b[2]), (84, a[5]),
             (96, a[6]), (101, pb), (108, pa)]
    if split:
        reads.insert(7, (61, 1 - s))
    if initial:
        events = [(t + 100, mask) for t, mask in events]
        events.append((0, 4))
    data = initial
    for us, value in reads:
        if value != data:
            events.append((us * 50 - 20 + 100 * initial, 4))
            data = value
    if data:
        events.append((5750 + 100 * initial, 4))
    return sorted(events), 8000 + 100 * initial
