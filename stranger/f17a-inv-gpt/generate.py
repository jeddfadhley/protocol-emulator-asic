"""Generate signal.txt and messages.json beside this script for run_receive.py."""
import argparse
import json
from pathlib import Path
import random

BASE = Path(__file__).parent
RATIOS = ((3, 1), (4, 3), (3, 4), (1, 3))
# Exact inclusive limits as (LOW,HIGH), beyond normal sender variation.
LIMITS = (((150, 40), (96, 40)), ((70, 42), (48, 45)),
          ((45, 48), (42, 70)), ((40, 96), (40, 150)))


def cells(data):
    check = 0xA5
    for byte in data:
        check = ((check * 2 & 255) | (check >> 7)) ^ byte
    for byte in data + [check]:
        for shift in (6, 4, 2, 0):
            yield (byte >> shift) & 3


def runs(messages, mode, rng):
    """Alternating LOW, HIGH, ... starting and ending with idle LOW."""
    yield 1
    for index, msg in enumerate(messages):
        jitter = mode == "mixed"
        u = {"fast": 50, "slow": 200, "example": 100, "all": 50}.get(mode)
        if mode == "limits":
            yield (40, 999)[index % 2]
        elif jitter:
            yield round(2 * rng.uniform(50, 200) + rng.uniform(-2, 2))
        else:
            yield 2 * u
        ideal = rng.random() - 0.5
        for i, value in enumerate(cells(msg)):
            if mode == "limits":
                if index == 2:
                    yield from ((999, 333), (999, 749), (749, 999), (333, 999))[value]
                elif index == 3:
                    yield from ((96, 40), (43, 40), (40, 43), (40, 96))[value]
                else:
                    yield from LIMITS[value][index % 2]
                continue
            if jitter:
                # Use shared edge times, including both jitter and rounding.
                # Resample if a shortest pulse falls below the sender minimum.
                while True:
                    unit = (rng.choice((50, 200)) if i % 3 == 0
                            else rng.uniform(50, 200))
                    a, b = RATIOS[value]
                    rise = ideal + a * unit
                    fall = rise + b * unit
                    r = round(rise + rng.uniform(-2, 2))
                    f = round(fall + rng.uniform(-2, 2))
                    if min(r, f - r) >= 50:
                        yield r
                        yield f - r
                        ideal = fall - f
                        break
            else:
                for n in RATIOS[value]:
                    yield n * u
        if mode == "limits":
            yield 1000
        elif jitter:
            yield rng.randint(1250, 6200)
        else:
            yield 1250


def dataset(mode, rng):
    if mode == "example":
        return [[27], [18, 200]]
    if mode == "limits":
        return [[27, 228, 0, 255]] * 4
    if mode == "all":
        return [list(range(i, i + 16)) for i in range(0, 256, 16)]
    if mode == "mixed":
        return [[rng.randrange(256) for _ in range(n)] for n in range(1, 17)]
    return [[0], [255], [27], [18, 200], [0x55, 0xaa], [0xf0, 0x0f],
            [0, 255] * 3, [rng.randrange(256) for _ in range(16)]]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["example", "fast", "slow", "mixed", "all", "limits"])
    parser.add_argument("--seed", type=int, default=17)
    args = parser.parse_args()
    rng = random.Random(args.seed)
    messages = dataset(args.mode, rng)
    t = 0
    with (BASE / "signal.txt").open("w") as out:
        for index, duration in enumerate(runs(messages, args.mode, rng)):
            print(t, format((index % 2) << 16, "x"), file=out)
            t += duration
        print(t, 0, file=out)
    (BASE / "messages.json").write_text(json.dumps(
        [dict(msg=m, bits=8 * len(m)) for m in messages]))
