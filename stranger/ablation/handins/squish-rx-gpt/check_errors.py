"""Negative tests. The kit treats the error exception as a failed receive,
so check for that specific report. Run from the repository root.
"""

import subprocess
import sys
from pathlib import Path

from signals import symbols, write


def malformed():
    a = [5 * n for n in symbols([240])]
    b = [5 * n for n in symbols([180])]
    yield "short tail", a, 249
    yield "lone flip", [], 250
    yield "no data", [60], 250
    yield "missing snap", a[:-1], 250
    yield "bad snap", a[:-1] + [55], 250
    yield "wall then gap", a[:-1] + [250] + b, 250
    yield "seven bits", b[:-1], 250
    yield "nine bits", b + [65], 250
    yield "seventeen bytes", [n * 5 for n in symbols([0x55] * 17)], 250
    yield "unchanged length", [60, 60] + a[2:], 250
    yield "wrong step", [60, 70] + a[2:], 250
    yield "reference after wrap", [65536 + 60] + b[1:], 250
    for d in (82, 120, 249):
        yield f"gap {d}", b + [d] + a, 250
    for d in (1, 13, 30, 31, 32, 38):
        yield f"glitch {d}", [d, 1, 59-d] + a[1:], 250
    for i, d in enumerate(a):
        for error in (-2, 2):
            yield f"symbol {i} {error:+}", a[:i] + [d + error] + a[i+1:], 250


if __name__ == "__main__":
    prefix = str(Path(__file__).with_name("reject"))
    args = [sys.executable, "stranger/kit/ablation_check.py",
            "stranger/kit/run_receive.py", "squish-rx",
            prefix + ".txt", prefix + ".json"]
    count = 0
    for name, intervals, tail in malformed():
        write(prefix, [[240]], intervals, idle=count % 2, tail=tail)
        result = subprocess.run(args + sys.argv[1:], text=True, capture_output=True)
        if ("ValueError('Invalid SQUISH capture')" not in result.stdout
                or "ABLATION RULE: OK" not in result.stdout):
            sys.exit(f"{name}: {result.stdout} {result.stderr}")
        count += 1
    print(f"{count} malformed signals rejected")
