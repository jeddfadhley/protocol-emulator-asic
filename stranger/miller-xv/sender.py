"""Write SIGNAL.txt and MSGS.json beside this script for run_receive.py."""

import argparse
import json
import math
from pathlib import Path
import random


def byte_bits(value):
    return f"{value:08b}"[::-1]


def standard(values):
    result = ""
    for value in values:
        bits = byte_bits(value)
        result += bits + str(1 - bits.count("1") % 2)
    return result


def messages(suite, rng):
    if suite == "short":
        return [f"{value:07b}" for value in range(128)]
    if suite == "wrap":
        return [standard([v] * 67) for v in [0, 255, 85, 170] * 4]
    if suite == "long":
        return [standard([v] * 67) for v in [0, 255, 85, 170]] + [
            standard(rng.randrange(256) for _ in range(67))]
    if suite == "idle":
        return ["0110010", "0101001"] * 10
    # REQA, WUPA, anticollision, HLTA with CRC_A, and split UID bytes.
    return [byte_bits(0x26)[:7], byte_bits(0x52)[:7], "0000000", "1111111", "1010101",
            standard([0x93, 0x20]), standard([0x50, 0, 0x57, 0xcd])] + [
        standard([0x93, 0x20 + n]) + "1010010"[:n] for n in range(1, 8)]


def signal(frames, timing, rng, lead):
    changes = [(0, 0x10000)]
    t = 1010 + lead  # allow even the earliest first edge the full lead-in
    for index, bits in enumerate(frames):
        mode = timing
        if mode == "mixed":
            mode = ("fast", "slow", "random", "nominal")[index % 4]
        if mode == "random":
            fc = rng.uniform(13_553_000, 13_567_000)
        else:
            fc = {"fast": 13_567_000, "slow": 13_553_000, "nominal": 13_560_000}[mode]
        period = 128 * 50_000_000 / fc
        minimum = math.ceil(1172 * 50_000_000 / fc)

        def gap():
            if mode == "slow":
                return 50_000
            if mode == "random":
                return rng.randint(minimum, 50_000)
            return minimum

        if index == 0:
            t += gap()
        # SOC is a Z, equivalent to zero for the next data decision.
        pauses = [0]
        previous = "0"
        for cell, bit in enumerate(bits + "0", 1):
            if bit == "1":
                pauses.append(cell + 0.5)
            elif previous == "0":
                pauses.append(cell)
            previous = bit

        for i, offset in enumerate(pauses):
            if mode == "random":
                jitter, width = rng.uniform(-10, 10), rng.randint(100, 150)
            elif mode == "nominal":
                jitter, width = 0, 125
            else:
                sign = 1 if mode == "fast" else -1
                jitter = sign * (10 if i % 2 else -10)
                width = 100 if mode == "fast" else 150
            fall = round(t + offset * period + jitter)
            changes.extend([(fall, 0), (fall + width, 0x10000)])
        # Include both EOC cells, the last of which is silent.
        t += (len(bits) + 3) * period + gap()
    changes.append((math.ceil(t), 0x10000))
    return changes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", choices=["mixed", "short", "long", "wrap", "idle"])
    parser.add_argument("timing", choices=["fast", "slow", "random", "nominal", "mixed"])
    parser.add_argument("--seed", type=int, default=14443)
    parser.add_argument("--lead", type=int, default=0)
    args = parser.parse_args()
    rng = random.Random(args.seed)
    frames = messages(args.suite, rng)
    changes = signal(frames, args.timing, rng, args.lead)
    here = Path(__file__).resolve().parent
    (here / "SIGNAL.txt").write_text("".join(f"{t} {v:x}\n" for t, v in changes))
    (here / "MSGS.json").write_text(json.dumps([{"msg": f, "bits": len(f)} for f in frames]))
