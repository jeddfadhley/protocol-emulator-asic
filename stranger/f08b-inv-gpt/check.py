"""Run from the repository root with python3 -B stranger/f08b/check.py."""

import json
from pathlib import Path
import random
import re
import subprocess
import sys
from tempfile import TemporaryDirectory


def check_trace(path, start, end, messages):
    # Expand only the judged clocks and wires. The trace includes setup.
    samples = bytearray(end)
    for line in path.read_text().splitlines():
        clock, value = line.split()
        samples[int(clock):] = bytes([int(value, 16) & 15]) * (end - int(clock))
    samples = samples[start:]
    assert samples[0] == samples[-1] == 0
    strobe, data = [], []
    for i in range(1, len(samples)):
        diff = samples[i] ^ samples[i - 1]
        if diff & 1:
            strobe.append(i)
        if diff & 14:
            data.append((i, samples[i] >> 1))

    # Idle endpoints make every successive pair a rise and a fall.
    assert len(strobe) % 2 == 0
    if strobe:
        assert len(samples) - strobe[-1] >= 250
    groups = []
    for r, f in zip(strobe[::2], strobe[1::2]):
        assert f - r in (40, 80), (r, f)
        if groups:
            low = r - groups[-1][-1][1]
            assert low in (60, 500), (r, low)
        if not groups or low == 500:
            groups.append([])
        groups[-1].append((r, f, samples[r] >> 1))

    decoded, expected_data = [], []
    for group in groups:
        assert len(group) in range(4, 35, 2)
        nibbles = []
        previous = 0
        for r, f, d in group:
            if d != previous:
                expected_data.append((r - 30, d))
            previous = d
            nibbles.append(d + (8 if f - r == 80 else 0))
        if previous:
            expected_data.append((group[-1][1] + 30, 0))
        frame = [16 * h + l for h, l in zip(nibbles[::2], nibbles[1::2])]
        check = 0xA5
        for b in frame[:-1]:
            check = (((check << 1) | (check >> 7)) & 255) ^ b
        assert check == frame[-1], (frame, check)
        decoded.append(frame[:-1])
    # Exact data transitions also exclude any glitches in the keep-out windows.
    assert data == expected_data
    assert decoded == messages, (decoded, messages)
    return len(strobe) // 2


def run_case(directory, name, messages):
    source, trace = directory / "messages.json", directory / "trace.txt"
    source.write_text(json.dumps([{"msg": m, "bits": 8 * len(m)} for m in messages]))
    report = subprocess.check_output(
        [sys.executable, "-B", "stranger/kit/run_tx.py", "f08b", source, "--trace", trace],
        text=True)
    assert "host rule: OK" in report, report
    end = int(re.search(r"(\d+) clocks,", report)[1])
    start = int(re.search(r"returned at clock (\d+)", report)[1])
    pulses = check_trace(trace, start, end, messages)
    print(f"{name} passed, {len(messages)} messages, {pulses} pulses, {end} clocks", flush=True)


def main():
    rng = random.Random(0xF08B)
    lengths = [[0], [60, 167]] + [[rng.randrange(256) for _ in range(n)] for n in range(3, 17)]
    with TemporaryDirectory(dir=Path(__file__).resolve().parent) as temp:
        directory = Path(temp)
        run_case(directory, "Idle", [])
        run_case(directory, "Lengths 1..16", lengths)
        run_case(directory, "All bytes", [list(range(i, i + 16)) for i in range(0, 256, 16)])
        run_case(directory, "Zero payloads", [[0] * 16 for _ in range(16)])
        run_case(directory, "Long payload pulses", [[255] * 16 for _ in range(16)])
        for i in range(0, 256, 16):
            run_case(directory, f"Single bytes {i}..{i + 15}", [[n] for n in range(i, i + 16)])


if __name__ == "__main__":
    main()
