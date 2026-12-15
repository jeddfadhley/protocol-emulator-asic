"""Standalone model test. Run with python3 stranger/f05a/check.py."""

import json
from pathlib import Path
import random
import re
import subprocess
import sys
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent


def cases():
    yield "examples", [[180], [1, 255], [255, 255, 255]]
    rng = random.Random(0xF05A)
    yield "lengths", [[rng.randrange(256) for _ in range(n)] for n in range(1, 17)]
    yield "long", [[b] * 16 for b in (0, 255, 85, 170, 27, 228)] + [
        # Start with all threes and decrease the weight-p dibit by one.
        # For p = 37 and 33, X reaches 502 and 506 before final reduction.
        [255 - (64 if i == (p - 1) // 4 else 0) for i in range(16)]
        for p in (37, 33)
    ] + [list(range(start, start + 16)) for start in range(0, 256, 32)]
    yield "single", [[b] for b in range(256)]

    # Four bytes of zeros have sum 136. Add 0..250 using positions 16..1.
    sweep = []
    for extra in range(251):
        value = 0
        for weight in range(16, 0, -1):
            d = min(3, extra // weight)
            extra -= weight * d
            value |= d << (2 * (16 - weight))
        assert extra == 0
        sweep.append(list(value.to_bytes(4, "big")))
    yield "residues", sweep


def runs(trace, start, end):
    # Clip to the judged interval and coalesce changes on unjudged pins.
    level = None
    for line in trace.read_text().splitlines():
        time, pins = line.split()
        t, bit = int(time), int(pins, 16) & 1
        if t <= start:
            level = bit
        elif bit != level:
            yield level, t - start
            start, level = t, bit
    yield level, end - start


def decode(wave):
    # Require exact nominal time for every pulse and at least 20T for
    # each idle (including first and last). This is stricter than decoding
    # with the receiver windows.
    stream = iter(wave)
    first, length = next(stream)
    assert first == 1 and length >= 800
    gaps = [length]
    messages, checks = [], []
    for pulse in stream:
        assert pulse == (0, 160), pulse
        digits = []
        for level, length in stream:
            assert level == 1
            if length >= 800:
                gaps.append(length)
                break
            assert length in (40, 80, 120, 160), length
            digits.append(length // 40 - 1)
            assert next(stream, None) == (0, 40)
        else:
            raise AssertionError("frame missing final idle")
        assert 8 <= len(digits) <= 68 and len(digits) % 4 == 0
        data = [64*a + 16*b + 4*c + d for a, b, c, d in zip(*[iter(digits)] * 4)]
        check = data.pop()
        expected = sum(i * (d + 1) for i, d in enumerate(digits[:-4], 1)) % 251
        assert check == expected, (data, check, expected)
        messages.append(data)
        checks.append(check)
    return messages, checks, gaps


def test(folder, name, messages):
    source, trace = folder / "messages.json", folder / "trace.txt"
    source.write_text(json.dumps([{"msg": m, "bits": 8 * len(m)} for m in messages]))
    result = subprocess.check_output(
        [sys.executable, str(HERE.parent / "kit" / "run_tx.py"), "f05a",
         str(source), "--trace", str(trace)], text=True)
    assert "host rule: OK" in result
    end, start = map(int, re.search(
        r"(\d+) clocks, .*setup\(\) returned at clock (\d+)", result).groups())
    decoded, checks, gaps = decode(runs(trace, start, end))
    assert decoded == messages
    if name == "examples":
        assert checks == [21, 118, 61]
    if name == "residues":
        assert set(checks) == set(range(251))
    print(f"{name}: {len(messages)} frames, {end} clocks, "
          f"shortest idle {min(gaps)}, host rule OK", flush=True)


if __name__ == "__main__":
    with TemporaryDirectory(dir=HERE) as temp:
        for group, batch in cases():
            test(Path(temp), group, batch)
