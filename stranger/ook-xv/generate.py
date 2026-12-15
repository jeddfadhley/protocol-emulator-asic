"""Build local inputs for stranger/kit/run_receive.py. Run from any directory."""

import json
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
CLOCK = 50_000_000


def encode(msg):
    nibbles = [int(c, 16) for c in
               f"{msg['id']:04x}{msg['channel']:x}{msg['rolling']:02x}{msg['flags']:x}"]
    nibbles.extend(msg["data"])
    check = sum(nibbles) % 256
    nibbles.extend([check & 15, check >> 4])
    bits = [1] * 24 + [0, 1, 0, 1]
    for n in nibbles:
        bits.extend((n >> i) & 1 for i in range(4))
    return bits


def waveform(msg, start, rate, skew, jitter):
    period = CLOCK / rate
    bits = encode(msg)
    level = 0
    changes = []
    halves = [v for bit in bits for v in (bit, 1 - bit)]
    for i, value in enumerate(halves + [0]):
        if level == value:
            continue
        # Skew the falling edge only. The first rise sets the gap.
        offset = (0 if value else skew / 2) + (jitter(i, value) if i else 0)
        changes.append((start + round((i / 2 + offset) * period), value << 16))
        level = value
    return changes, start + round(len(bits) * period)


def write_case(name, cases):
    signal = [(0, 0)]
    t = 1
    expected = []
    for msg, rate, skew, jitter, gap_ms in cases:
        changes, end = waveform(msg, t, rate, skew, jitter)
        signal.extend(changes)
        t = end + round(gap_ms * CLOCK / 1000)
        expected.append({"msg": msg, "bits": 32 + 4 * len(msg["data"])})
    signal.append((t, 0))
    (HERE / (name + ".txt")).write_text("".join(f"{c} {v:x}\n" for c, v in signal))
    (HERE / (name + ".json")).write_text(json.dumps(expected, indent=2) + "\n")


def main():
    rng = random.Random(43392)
    sample = dict(id=63524, channel=1, rolling=167, flags=4, data=[5, 2, 0, 8, 3, 6, 0])
    zero = dict(id=0, channel=0, rolling=0, flags=0, data=[0])
    ones = dict(id=65535, channel=15, rolling=255, flags=15, data=[15] * 12)
    alternating = dict(id=0xa55a, channel=10, rolling=0x55, flags=5, data=[5, 10] * 3)
    high = dict(id=65535, channel=15, rolling=255, flags=15, data=[8])
    mixed = dict(id=0x0123, channel=4, rolling=0x56, flags=7, data=list(range(8, 16)))

    def wide(i, value):
        return -0.01 if value else 0.01

    def narrow(i, value):
        return -wide(i, value)

    def random_jitter(i, value):
        return rng.uniform(-0.01, 0.01)

    nominal = (sample, 1024, 0, lambda i, v: 0, 10)
    write_case("example", [nominal])
    write_case("corners", [
        (zero, 1003.5, 0.10, wide, 5),
        (ones, 1044.5, -0.10, narrow, 10),
        (alternating, 1003.5, -0.10, narrow, 5),
        (high, 1044.5, 0.10, wide, 5),
        nominal,
        (mixed, 1021.8, 0.045, random_jitter, 5),
    ])


if __name__ == "__main__":
    main()
