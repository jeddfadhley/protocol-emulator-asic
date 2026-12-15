"""Generate SIGNAL.txt and MSGS.json beside this script for run_receive.py."""

import argparse
import json
from pathlib import Path
from random import Random

HERE = Path(__file__).resolve().parent
# value, sign, unit, period in clocks, high fraction, DATA delay fraction
CASES = [
    (0, False, False, 500, .25, .10),
    (65535, True, True, 800, .50, .50),
    (12345, True, False, 500, .50, .50),
    (0xaaaa, False, True, 800, .25, .10),
    (0x5555, True, True, 631, .36, .29),
    (0, True, True, 723, .43, .44),
]


def single_bit_cases(batch):
    """Exercise one of the 18 payload bits per frame, six per batch."""
    rng = Random(17)
    cases = [((1 << bit) & 0xffff, bit == 16, bit == 17, rng.randint(500, 800),
              rng.uniform(.25, .50), rng.uniform(.10, .50)) for bit in range(18)]
    return cases[6 * batch:6 * (batch + 1)]


def generate(cases, initial_idle, intervals, seed):
    rng = Random(seed)
    changes = [(0, 0)]
    items = []

    def drive(t, clock, data):
        pins = (clock << 16) | (data << 17)
        if changes[-1][1] != pins:
            assert t > changes[-1][0]
            changes.append((t, pins))

    start = initial_idle
    for i, (value, negative, inch, period, duty, delay) in enumerate(cases):
        msg = dict(value=value, negative=negative, inch=inch)
        items.append(dict(msg=msg, bits=18))
        bits = [(value >> k) & 1 for k in range(16)]
        bits.extend([0, 0, 0, 0, int(negative), 0, 0, int(inch)])
        high = round(period * duty)
        # Offset edges within +/-10 clocks, including a shortest high.
        rise = start
        prev_fall = start - (period - high)
        for k, bit in enumerate(bits):
            fall = start + k * period + high + (rng.randint(-10, 10) if k != 1 else -10)
            drive(prev_fall + round(delay * (rise - prev_fall)), 0, bit)
            drive(rise, 1, bit)
            drive(fall, 0, bit)
            prev_fall = fall
            jitter = 10 if k == 0 else rng.randint(0, 10)
            rise = start + (k + 1) * period + jitter
        drive(fall + round(delay * (rise - fall)), 0, 0)
        start += intervals[i % len(intervals)]
    changes.append((rise, 0))
    (HERE / "SIGNAL.txt").write_text("".join(f"{t} {v:x}\n" for t, v in changes))
    (HERE / "MSGS.json").write_text(json.dumps(items, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compact", action="store_true",
                        help="shorten inter-frame spacing to 25,000 clocks for quick checks")
    parser.add_argument("--idle", type=int, default=1000, help="initial idle in clocks")
    parser.add_argument("--seed", type=int, default=24)
    parser.add_argument("--single-bit", type=int, choices=range(3), help="single-bit batch")
    args = parser.parse_args()
    intervals = [25000] if args.compact else [5000000, 7500000, 5000000, 5000000, 5000000]
    cases = CASES if args.single_bit is None else single_bit_cases(args.single_bit)
    generate(cases, args.idle, intervals, args.seed)
