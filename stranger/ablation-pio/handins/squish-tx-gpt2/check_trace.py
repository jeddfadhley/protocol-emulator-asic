"""Check a run_tx.py capture. Pass MSGS.json TRACE.txt SETUP_CLOCK TOTAL_CLOCKS."""

import json
import sys


def decode(times):
    """Decode one frame, requiring nominal timing even where +/-1 would pass."""
    lengths = []
    for a, b in zip(times, times[1:]):
        n, error = divmod(b - a, 5)
        assert error == 0 and 8 <= n <= 16, (a, b, "spacing")
        lengths.append(n)
    assert lengths and lengths[0] == 12, (times[0], "reference")
    bits = []
    for p, n in zip(lengths, lengths[1:]):
        if p in (8, 16):
            assert n == 12, (times[0], "snap", p, n)
        else:
            assert abs(n - p) == 1, (times[0], "step", p, n)
            bits.append("1" if n > p else "0")
    assert lengths[-1] not in (8, 16), (times[0], "missing final snap")
    assert 8 <= len(bits) <= 128 and len(bits) % 8 == 0, len(bits)
    return [int("".join(bits[i:i + 8]), 2) for i in range(0, len(bits), 8)]


def check(messages, changes, start, end):
    frames = []
    gaps = []
    level = None
    for clock, value in changes:
        bit = value & 1
        if clock <= start:
            level = bit
            continue
        if bit == level:
            continue
        level = bit
        if not frames or clock - frames[-1][-1] >= 250:
            if frames:
                gaps.append(clock - frames[-1][-1])
            frames.append([])
        frames[-1].append(clock)
    assert not frames or end - frames[-1][-1] >= 250, "short tail"
    decoded = [decode(frame) for frame in frames]
    assert len(decoded) == len(messages), (len(decoded), len(messages))
    for i, (actual, expected) in enumerate(zip(decoded, messages)):
        assert actual == expected, (i, actual, expected)
    symbols = sum(len(f) - 1 for f in frames)
    print(f"{len(frames)} messages, {symbols} exact symbols, "
          f"minimum gap {min(gaps, default=None)}, "
          f"tail {end - frames[-1][-1] if frames else end - start}")


if __name__ == "__main__":
    msg_path, trace_path, start, end = sys.argv[1:]
    with open(msg_path) as f:
        messages = [item["msg"] for item in json.load(f)]
    with open(trace_path) as f:
        changes = [(int(t), int(v, 16)) for t, v in map(str.split, f)]
    check(messages, changes, int(start), int(end))
