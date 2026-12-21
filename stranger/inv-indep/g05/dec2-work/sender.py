"""Test sender for Last Standing. Emit nominal (tick, wire mask to toggle)."""


def cells(bits):
    events = []
    previous = 0
    for i, bit in enumerate(bits):
        t = 200 * i
        if bit != previous:
            events.append((t, 2))
        events.extend([(t + 50, 1), (t + 150, 1)])
        previous = bit
    end = 200 * len(bits)
    if previous:
        events.append((end, 2))
    return events, end + 2000


def send(counts):
    bits = []
    for r in range(max(counts) + 1):
        for count in counts[::(-1) ** r]:
            if count >= r:
                bits.append(int(count > r))
    # Each index contributes exactly 'count' ones before its zero.
    return cells(bits + [sum(counts) % 2])
