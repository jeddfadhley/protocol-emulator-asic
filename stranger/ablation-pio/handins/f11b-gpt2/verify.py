"""Generate message sets or decode a run_tx.py changes trace.

python3 verify.py generate mixed > messages.json
python3 verify.py check messages.json trace.txt SETUP_CLOCK
"""
import argparse
import json
import random


def messages(suite):
    rng = random.Random(1102)
    if suite == "mixed":
        cases = [[], [167], [0, 255], [255] * 3, [0] * 4]
        cases += [[rng.randrange(256) for _ in range(n)] for n in range(5, 16)]
    elif suite == "long":
        cases = [[0] * 15, [255] * 15, [0x55, 0xAA] * 7 + [0x80]]
        cases += [[rng.randrange(256) for _ in range(15)] for _ in range(13)]
    else:
        cases = [[], [], [0], [255], [], [167], [128], [1]] * 2
    return [{"msg": {"data": d}, "bits": len(d) * 8} for d in cases]


def crc(data):
    c = 255
    for byte in data:
        c ^= byte
        for _ in range(8):
            c = ((c << 1) ^ (0x31 if c & 128 else 0)) & 255
    return c


def changes(path):
    with open(path) as f:
        for line in f:
            clock, pins = line.split()
            yield int(clock), int(pins, 16)


def edges(changes, start):
    prev = None
    for t, pins in changes:
        v = pins & 3
        if t <= start:
            prev = v
            continue
        if prev is None:
            raise ValueError("no initial pin sample")
        for w in (0, 1):
            if (prev ^ v) >> w & 1:
                yield t - start, w, v >> w & 1
        prev = v
    assert prev == 3, "not idle at end"


def check(items, changes, start):
    assert crc(b"123456789") == 0xF7 and crc([1, 167]) == 0x1E
    changes = list(changes)
    assert next(v & 3 for t, v in reversed(changes) if t <= start) == 3
    stream = edges(changes, start)
    gaps, seen = [], set()
    previous = None
    count = 0
    for i, item in enumerate(items):
        announce = [next(stream) for _ in range(4)]
        origin = announce[0][0]
        if previous is not None:
            gaps.append(origin - previous)
            assert gaps[-1] >= 1000, (i, gaps[-1])
        assert [(w, bit) for t, w, bit in announce] == [(0, 0), (1, 0), (0, 1), (1, 1)]
        s = announce[-1][0] - origin
        assert 570 <= s <= 1870
        def units(d, k):
            return abs(48 * d - 4 * k * s) <= s
        for a, b in zip(announce, announce[1:]):
            assert units(b[0] - a[0], 4)
        # Also require our chosen exact rate and zero jitter throughout.
        assert [t - origin for t, w, b in announce] == [0, 512, 1024, 1536]
        lead = origin + s
        bits = ""
        values = []
        while True:
            t, w, level = next(stream)
            lag, other, level2 = next(stream)
            assert units(t - lead, 6) and w != other, (i, t, lag)
            length, = [k for k in range(1, 5) if units(lag - t, k)]
            assert t == origin + 128 * (18 + 6 * len(values)), (i, len(values), t, origin)
            assert lag == t + 128 * length
            assert level == level2 == len(values) % 2
            value = 4 * w + length - 1
            values.append(value)
            bits += f"{value:03b}"
            lead = t
            if len(bits) >= 4:
                n = int(bits[:4], 2)
                if len(values) == 2 * ((12 + 8 * n + 5) // 6):
                    break
        previous = lag
        end = 4 + n * 8
        data = [int(bits[j:j+8], 2) for j in range(4, end, 8)]
        assert data == item["msg"]["data"], (i, data)
        assert int(bits[end:end+8], 2) == crc([n] + data), (i, bits)
        assert "1" not in bits[end+8:], (i, bits)
        if data == [167]:
            assert values == [0, 6, 4, 7, 0, 7, 4, 0]
        count += len(values)
        seen.update(values)
    assert next(stream, None) is None, "extra edges"
    print(f"Decoded {len(items)} messages, {count} cells, values {sorted(seen)}, "
          f"minimum gap {min(gaps, default=None)}, exact timing")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    command = p.add_subparsers(dest="action", required=True)
    command.add_parser("generate").add_argument("suite", choices=["mixed", "long", "short"])
    c = command.add_parser("check")
    c.add_argument("messages")
    c.add_argument("trace")
    c.add_argument("setup_clock", type=int)
    args = p.parse_args()
    if args.action == "generate":
        print(json.dumps(messages(args.suite)))
    else:
        with open(args.messages) as f:
            check(json.load(f), changes(args.trace), args.setup_clock)
