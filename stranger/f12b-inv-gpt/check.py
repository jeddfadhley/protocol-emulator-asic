"""Local waveform tests. Run with python3 -B stranger/f12b/check.py."""

import json
from pathlib import Path
import random
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent


def decode(changes, start, stop):
    """Decode at CLK falls and enforce nominal timing for one frame per burst."""
    edges = []
    pulses = []
    level = None
    for t, pins in changes:
        pins &= 3
        if t <= start:
            level = pins
            continue
        assert t < stop
        if not pulses and not edges:
            assert level == 0, "capture did not start idle"
        if (pins ^ level) & 2:
            edges.append((t, pins >> 1))
        if (pins ^ level) & 1:
            if pins & 1:
                rise = t
            else:
                pulses.append((rise, t, pins >> 1))
        level = pins
    assert level == 0, "capture did not end idle"

    frames = []
    expected_edges = []
    prev_fall = None
    prev_bit = 0
    gaps = []
    for rise, fall, bit in pulses:
        if prev_fall is None or rise - prev_fall >= 1000:
            if prev_fall is not None:
                gaps.append(rise - prev_fall)
                if prev_bit:
                    expected_edges.append((prev_fall + 25, 0))
            assert fall - rise == 150 and bit == 1, ("SYNC", rise)
            expected_edges.append((rise - 25, 1))
            frames.append([])
        else:
            assert rise - prev_fall == fall - rise == 50, ("slot", rise)
            if bit != prev_bit:
                expected_edges.append((prev_fall + 25, bit))
            frames[-1].append(bit)
        prev_fall, prev_bit = fall, bit
    if prev_fall is not None:
        gaps.append(stop - prev_fall)
        if prev_bit:
            expected_edges.append((prev_fall + 25, 0))
    assert all(g >= 1000 for g in gaps), gaps
    assert edges == expected_edges, "DAT edge timing or level mismatch"

    messages = []
    for slots in frames:
        width, rem = divmod(len(slots), 13)
        assert not rem and 2 <= width <= 9, ("slot count", len(slots))
        rows = [slots[i:i + width] for i in range(0, len(slots), width)]
        assert all(sum(row) % 2 == 1 for row in rows), ("row parity", rows)
        values = []
        for col in list(zip(*rows))[:-1]:
            assert sum(col) % 2 == 0, ("column parity", col)
            values.append(int("".join(map(str, col[:12])), 2))
        messages.append(values)
    print(f"{len(frames)} frames, {len(pulses)} pulses, {len(edges)} DAT edges,"
          f" shortest gap {min(gaps, default=None)} clocks")
    return messages


def run(messages):
    with TemporaryDirectory(dir=HERE) as work:
        inputs = Path(work) / "messages.json"
        trace = Path(work) / "trace.txt"
        inputs.write_text(json.dumps([{"msg": m, "bits": 12 * len(m)} for m in messages]))
        result = subprocess.check_output(
            [sys.executable, "-B", str(HERE.parent / "kit" / "run_tx.py"),
             "f12b", str(inputs), "--trace", str(trace)], text=True)
        assert "host rule: OK" in result
        stop, start = map(int, re.search(
            r"(\d+) clocks, .*setup\(\) returned at clock (\d+)", result).groups())
        changes = [(int(t), int(v, 16)) for t, v in
                   (line.split() for line in trace.read_text().splitlines())]
        print(f"{stop} clocks, host rule OK")
        assert decode(changes, start, stop) == messages


if __name__ == "__main__":
    run([])
    run([[2748, 5], [0], [4095], [1], [2048], [0] * 8, [4095] * 8,
         [0x555, 0xAAA] * 4] + [[1 << n for n in range(c)] for c in range(1, 9)])
    rng = random.Random(12345)
    run([[rng.randrange(4096) for _ in range(c)]
         for c in [8, 1, 7, 2, 6, 3, 5, 4] * 2])
    run([[rng.randrange(4096) for _ in range(8)] for _ in range(16)])
