"""Run from the repository root with python3 stranger/f14b/check.py."""

import json
from pathlib import Path
import random
import re
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
GAPS = (60, 135, 210, 285)


def runs(trace, start, end):
    """Clip to the judged interval, merging changes on unrelated pins."""
    edges = []
    for line in trace.read_text().splitlines():
        clock, pins = line.split()
        t, v = int(clock), int(pins, 16) & 3
        if t <= start:
            edges = [(start, v)]
        elif t < end and v != edges[-1][1]:
            edges.append((t, v))
    for (t, v), (next_t, _) in zip(edges, edges[1:] + [(end, None)]):
        yield v, next_t - t


def decode(wave):
    """Demand nominal durations and the sender's full idle interval."""
    idle, width = next(wave)
    assert idle == 0 and width > 0
    messages = []
    frame = []
    pairs = 0
    for v, width in wave:
        assert v == 1 + pairs % 2 and width == 40, (v, width, pairs)
        low, gap = next(wave)
        assert low == 0
        if gap >= 2500:
            assert 8 <= pairs <= 68 and pairs % 4 == 0
            check = len(frame) - 1
            for byte in frame[:-1]:
                check = ((check * 2) % 256 + (check >> 7)) ^ byte
            assert frame[-1] == check, (frame, check)
            messages.append(frame[:-1])
            frame = []
            pairs = 0
        else:
            if pairs % 4 == 0:
                frame.append(0)
            frame[-1] = frame[-1] * 4 + GAPS.index(gap)
            pairs += 1
    assert pairs == 0
    return messages


def check(name, messages):
    with tempfile.TemporaryDirectory(dir=HERE) as folder:
        inputs = Path(folder) / "messages.json"
        trace = Path(folder) / "pins.txt"
        inputs.write_text(json.dumps([{"msg": m, "bits": 8 * len(m)} for m in messages]))
        log = subprocess.check_output(
            [sys.executable, "-B", "stranger/kit/run_tx.py", "f14b", inputs,
             "--trace", trace], text=True)
        assert "host rule: OK" in log, log
        end, start = map(int, re.search(
            r"(\d+) clocks, .*setup\(\) returned at clock (\d+)", log).groups())
        actual = decode(runs(trace, start, end))
        assert actual == messages, (actual, messages)
        print(f"{name}: {len(actual)} messages, {end} clocks, host rule OK", flush=True)


if __name__ == "__main__":
    rng = random.Random(0xF14B)
    mixed = [[rng.randrange(256) for _ in range(n)] for n in range(1, 17)]
    mixed[1] = [18, 196]
    check("lengths 1 through 16", mixed)
    values = list(range(256))
    rng.shuffle(values)
    check("every byte value", [values[i:i + 16] for i in range(0, 256, 16)])
    check("repeated patterns", [[b] * n for n in (1, 16)
                                for b in (0, 255, 85, 170, 27, 228, 128, 1)])
