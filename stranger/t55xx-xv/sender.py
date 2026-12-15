"""Generate a TASK.md carrier and expected messages for run_receive.py."""

import argparse
import json
import math
from pathlib import Path
import random


def messages(rng):
    def payload(n):
        return f"{rng.getrandbits(n):0{n}b}"

    return [
        "00",
        "110101",
        "10" + "0" * 32,
        "11" + "1" * 36,
        "10" + payload(68),
        "10" + payload(36),
        "11" + "01" * 34,
        "10",
        "10" + payload(32),
        "11" + payload(68),
    ]


def generate(mode, seed):
    rng = random.Random(seed)
    frames = messages(rng)
    fast, slow = mode == "fast", mode == "slow"

    def choose(lo, hi):
        return lo if fast else hi if slow else rng.randint(lo, hi)

    period = 398 if fast else 402 if slow else 400.25
    t = choose(1000, 2000)
    edges = [(0, 0)]

    def carrier(cycles):
        nonlocal t
        for _ in range(cycles):
            duty = choose(45, 55) / 100
            # Opposite jitter extrema shorten the high or low interval.
            edges.append((round(t) - choose(-4, 4), 1 << 16))
            edges.append((round(t + duty * period) + choose(-4, 4), 0))
            t += period  # whole cycles, including the final low part

    def power(lo, hi):
        carrier(choose(math.ceil(lo / period), math.floor(hi / period)))

    def gap(lo, hi):
        nonlocal t
        t += choose(math.ceil(lo * period) + 1, math.floor(hi * period) - 1)

    power(125000, 200000)
    for frame in frames:
        gap(10, 50)
        for bit in frame:
            carrier(choose(17, 31) if bit == "0" else choose(49, 63))
            gap(8, 30)
        if len(frame) in (38, 70):
            power(280000, 350000)
        else:
            power(30000, 50000)
    edges.append((round(t) + choose(1000, 2000), 0))
    return frames, edges


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("fast", "slow", "mixed"))
    parser.add_argument("--seed", type=int, default=5577)
    args = parser.parse_args()
    frames, edges = generate(args.mode, args.seed)
    out = Path(__file__).resolve().parent / args.mode
    out.with_suffix(".txt").write_text("".join(f"{c} {v:x}\n" for c, v in edges))
    out.with_suffix(".json").write_text(json.dumps(
        [{"msg": bits, "bits": len(bits)} for bits in frames]) + "\n")
    print(args.mode, len(frames), "frames,", edges[-1][0], "clocks")
