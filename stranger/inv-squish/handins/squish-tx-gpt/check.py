"""Run from the repository root with python3 -B stranger/squish-tx/check.py."""

import json
from pathlib import Path
import random
import re
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent


def decode(edges):
    """Apply TASK.md's single-message rules, also requiring exact timing."""
    lengths = []
    for a, b in zip(edges, edges[1:]):
        d = b - a
        n = (d + 2) // 5
        assert 8 <= n <= 16 and abs(d - 5*n) <= 1, (a, b, d)
        assert d == 5*n, ("off nominal", a, b, d)
        lengths.append(n)
    assert lengths and lengths[0] == 12, edges
    bits = ""
    for p, n in zip(lengths, lengths[1:]):
        if p in (8, 16):
            assert n == 12, lengths
        else:
            assert abs(n - p) == 1, lengths
            bits += "1" if n > p else "0"
    assert lengths[-1] not in (8, 16), lengths
    assert 8 <= len(bits) <= 128 and len(bits) % 8 == 0, bits
    return [int(bits[i:i+8], 2) for i in range(0, len(bits), 8)]


def verify(trace, start, end, messages):
    groups = []
    gaps = []
    level = None
    for line in trace.read_text().splitlines():
        clock, value = line.split()
        t, data = int(clock), int(value, 16) & 1
        assert t < end
        if t <= start:
            level = data
            continue
        if not groups:
            assert level == 0  # chosen setup level
        if data == level:
            continue
        level = data
        if not groups:
            groups.append([])
        elif t - groups[-1][-1] >= 250:
            gaps.append(t - groups[-1][-1])
            groups.append([])
        groups[-1].append(t)
    assert end - groups[-1][-1] >= 250
    assert len(groups) == len(messages), (len(groups), len(messages))
    for i, (group, msg) in enumerate(zip(groups, messages)):
        got = decode(group)
        assert got == msg, (i, got, msg)
    if messages[0] == [240]:
        assert [t - groups[0][0] for t in groups[0]] == [
            0, 60, 125, 195, 270, 350, 410, 465, 515, 560, 600, 660]
    print(f"{len(groups)} messages, {sum(map(len, groups))} flips, "
          f"min gap {min(gaps)}, final idle {end - groups[-1][-1]}, "
          f"{end} clocks, host rule OK", flush=True)


def check(messages):
    with tempfile.TemporaryDirectory(dir=HERE) as tmp:
        cases = Path(tmp) / "cases.json"
        trace = Path(tmp) / "trace.txt"
        cases.write_text(json.dumps([dict(msg=m, bits=8*len(m)) for m in messages]))
        output = subprocess.check_output(
            [sys.executable, "-B", "stranger/kit/run_tx.py", "squish-tx",
             cases, "--trace", trace], text=True)
        assert "host rule: OK" in output
        end, start = map(int, re.search(
            r"(\d+) clocks, \d+ pin changes; setup\(\) returned at clock (\d+)",
            output).groups())
        verify(trace, start, end, messages)


if __name__ == "__main__":
    check([[240], [180], [176, 0, 255], [7], [0]*16, [255]*16,
           [0x55]*16, [0xAA]*16, [0x81, 0xF0, 0x0F], [0xEF, 0x80], [1, 0]])
    rng = random.Random(20261220)
    check([[rng.randrange(256) for _ in range(n)] for n in range(1, 17)])
    check([[b]*16 for b in (0, 255, 0xF0, 0x0F, 0x55, 0xAA, 0xE5, 0x1A)]
          + [[rng.randrange(256) for _ in range(16)] for _ in range(8)])
    # At byte boundaries the effective previous length is even, with
    # walls already snapped. Exercise every byte from 12, 10 and 14.
    check([prefix + [b] for prefix in ([], [0x54], [0xAB]) for b in range(256)])
