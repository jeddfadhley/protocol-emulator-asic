"""Generate a nine-frame input for stranger/kit/run_receive.py."""

import argparse
import json
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
FAST, SLOW = 37500, 45833
TE = 50_000_000 / 1200


def generate(case, seed):
    rng = random.Random(seed)
    levels = [0x00, 0xff, 0x55, 0xaa, 0x80, 0x01, 0xfe, 0xc8, 0xc8]
    if case == "mixed":
        levels = [rng.randrange(256) for _ in range(9)]

    clock = 2000
    changes = [(0, 1)]

    def hold(level, length):
        nonlocal clock
        if level != changes[-1][1]:
            changes.append((clock, level))
        clock += length

    for byte in levels:
        if case == "mixed":
            rate = rng.randint(FAST, SLOW)
            halves = [rng.randint(max(FAST, rate - 833), min(SLOW, rate + 833))
                      for _ in range(18)]
            gap = rng.randint(round(22 * TE), round(30 * TE))
        else:
            halves = [FAST if case == "fast" else SLOW] * 18
            gap = round((22 if case == "fast" else 30) * TE)
        # Nine bits, with a leading zero for the start bit.
        for i, bit in enumerate(f"{byte:09b}"):
            hold(1 - int(bit), halves[2 * i])
            hold(int(bit), halves[2 * i + 1])
        hold(1, gap)

    changes.append((clock, 1))
    (HERE / f"{case}.txt").write_text(
        "".join(f"{t} {v << 16:x}\n" for t, v in changes))
    (HERE / f"{case}.json").write_text(
        json.dumps([{"msg": byte, "bits": 8} for byte in levels]) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=["fast", "slow", "mixed"])
    parser.add_argument("--seed", type=int, default=1200)
    args = parser.parse_args()
    generate(args.case, args.seed)
