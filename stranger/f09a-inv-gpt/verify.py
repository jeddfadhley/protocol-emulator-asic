"""Offline model/trace check. Run python3 stranger/f09a/verify.py from the root."""

import itertools
import json
from pathlib import Path
import random
import re
import subprocess
import sys


HERE = Path(__file__).resolve().parent
LENGTHS = (50, 75, 100)


def cases():
    rng = random.Random(0xF09A)
    yield "example and short strings", ["1011"] + [
        "".join(chars)
        for n in range(1, 7)
        for chars in itertools.product("01", repeat=n)
    ]
    yield "every length", [
        format(rng.getrandbits(n), f"0{n}b") for n in range(1, 121)
    ]
    yield "word boundaries", [
        (pattern * n)[:n]
        for n in range(16, 120, 16)
        for pattern in ("0", "1", "01", "10")
    ]
    yield "16 maximum-length messages", [
        f"{value:03b}" * 40 for value in range(8)
    ] * 2


def decode_frame(widths):
    assert len(widths) in range(9, 88, 2), widths
    # Require nominal durations, stronger than the receiver's windows.
    classes = [LENGTHS.index(width) for width in widths]
    p = classes.pop()
    pairs = [3 * a + b for a, b in zip(classes[::2], classes[1::2])]
    assert pairs[0] == 8 and 8 not in pairs[1:], pairs
    groups = pairs[1:-2]
    values = groups + [p]
    # Each v contributes to every prefix sum from its own position onwards.
    a = (1 + sum(values)) % 8
    b = (len(values) + sum(i * v for i, v in enumerate(reversed(values), 1))) % 8
    assert pairs[-2:] == [a, b], pairs
    bits = "".join(f"{g:03b}" for g in groups)
    assert bits.endswith("0" * p), bits
    return bits[:len(bits) - p]


def check_trace(path, start, end, sent):
    level = None
    edge = start
    widths = []
    frames = []
    gaps = []
    for line in path.read_text().splitlines():
        clock, pins = line.split()
        t, data = int(clock), int(pins, 16) & 1
        if t <= start:
            level = data
            continue
        if data == level:
            continue
        if edge == start:
            assert level == 0 and t > start, "missing initial idle"
        elif level == 0 and t - edge >= 500:
            frames.append(widths)
            widths = []
            gaps.append(t - edge)
        else:
            widths.append(t - edge)
        edge, level = t, data

    assert level == 0 and edge < end, "missing final idle"
    if widths:
        frames.append(widths)
    assert all(gap >= 1000 for gap in gaps), gaps
    assert len(frames) == len(sent), (len(frames), len(sent))
    for i, (runs, bits) in enumerate(zip(frames, sent)):
        decoded = decode_frame(runs)
        assert decoded == bits, (i, decoded, bits)
        if bits == "1011":
            assert runs == [100, 100, 75, 100, 75, 75, 75, 75, 75, 75, 100]
    return min(gaps)


def main():
    messages = HERE / "verify-messages.json"
    trace = HERE / "verify-trace.txt"
    for name, strings in cases():
        items = [{"msg": {"bits": s}, "bits": len(s)} for s in strings]
        messages.write_text(json.dumps(items))
        log = subprocess.check_output(
            [sys.executable, "-B", "stranger/kit/run_tx.py", "f09a",
             str(messages), "--trace", str(trace)], text=True
        )
        assert "host rule: OK" in log, log
        end = int(re.search(r"(\d+) clocks,", log)[1])
        start = int(re.search(r"returned at clock (\d+)", log)[1])
        gap = check_trace(trace, start, end, strings)
        print(f"{name} passed ({len(strings)} frames, {end} clocks, "
              f"shortest gap {gap})", flush=True)
        messages.unlink()
        trace.unlink()


if __name__ == "__main__":
    main()
