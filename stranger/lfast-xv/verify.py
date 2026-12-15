"""Run from the repository root with python3 -B stranger/lfast/verify.py."""

import json
import math
import random
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUNNER = HERE.parent / "kit" / "run_receive.py"
LENGTHS = (1, 4, 8, 12, 16, 32, 64, 36)
# Times in thousandths of a clock. A 1 ns displacement is 50 units.
CLOCK = 1000


def send(lengths, period, phase, jitter, gap, seed, fields=None):
    data = random.Random(seed)
    timing = random.Random(1000 + seed)
    items = []
    edges = [(0, 0)]
    t = 1001 * CLOCK + phase
    for i, length in enumerate(lengths):
        channel = 4 + (i + seed) % 8
        cts = ((i // 2) + seed) % 2
        if fields is not None:
            channel, cts = fields
        pattern = (i + seed) % 6
        if pattern < 4:
            payload = [(0, 255, 170, 85)[pattern]] * length
        elif pattern == 4:
            payload = ([0xA8, 0x4B] * length)[:length]
        else:
            payload = [data.randrange(256) for _ in range(length)]
        msg = dict(channel=channel, cts=cts, payload=payload)
        items.append(dict(msg=msg, bits=8 * length + 5))
        header = (LENGTHS.index(length) << 5) | (channel << 1) | cts
        bits = "1010100001001011" + f"{header:08b}"
        bits += "".join(f"{b:08b}" for b in payload) + "0"
        for bit in bits:
            level = int(bit) << 16
            if level != edges[-1][1]:
                if jitter == "random":
                    delta = timing.randint(-50, 50)
                else:
                    # +50 narrows each high pulse, -50 widens it.
                    delta = jitter if level else -jitter
                edges.append((math.ceil((t + delta) / CLOCK), level))
            t += period
        idle = 16 if i == len(lengths) - 1 else gap or timing.randint(16, 40)
        t += idle * period
    edges.append((math.ceil(t / CLOCK), 0))
    return "".join(f"{c} {v:x}\n" for c, v in edges), items


def check(case, signal, items, slow):
    path = HERE / f"signal-{case}.txt"
    truth = HERE / f"messages-{case}.json"
    path.write_text(signal)
    truth.write_text(json.dumps(items))
    args = [sys.executable, "-B", str(RUNNER), "lfast", str(path), str(truth)]
    if slow:
        args.extend(["--slow", "220"])
    result = subprocess.run(args, capture_output=True, text=True)
    if result.returncode:
        print(result.stdout, result.stderr)
        result.check_returncode()  # retain this input pair for replay
    print(case, "slow" if slow else "normal", *result.stdout.splitlines()[1:], flush=True)
    path.unlink()
    truth.unlink()


def main():
    mixed = LENGTHS + (64, 64, 64, 36, 8, 1)
    dense = (64,) * 7 + (16, 12, 8)
    cases = [
        (mixed, 9999, 0, 50, 16),
        (mixed, 10001, 0, -50, 40),
        (mixed, 10000, 0, "random", None),
        (dense, 9999, 951, 50, 16),
        (dense, 10001, 49, -50, 16),
        ((1,) * 14, 10000, 1, 50, 16),
        ((1,) * 10, 10000, 999, -50, 40),
        (mixed, 9999, 321, "random", None),
        (mixed, 10001, 738, "random", None),
        (mixed, Fraction("9999.6"), 500, "random", None),
        (mixed, Fraction("10000.7"), 945, "random", None),
    ]
    for seed, case in enumerate(cases):
        signal, items = send(*case, seed)
        print("case", seed, "signal clocks", signal.splitlines()[-1].split()[0], flush=True)
        for slow in (False, True):
            check(seed, signal, items, slow)
    for i in range(16):
        fields = (4 + i // 2, i % 2)
        signal, items = send(LENGTHS + (1, 4), 9999 if i % 2 else 10001,
                             i * 61, "random", None, 100 + i, fields)
        check(f"headers-{i}", signal, items, False)


if __name__ == "__main__":
    main()
