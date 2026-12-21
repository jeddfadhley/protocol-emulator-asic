"""Produce SEESAW test inputs for stranger/kit/run_receive.py."""
import argparse
import json
from pathlib import Path
import random


def crc(values):
    c = 255
    for b in values:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ (29 if c & 128 else 0)) & 255
    return c


def bursts(tag, data, corrupt=False):
    check = crc([tag] + data) ^ int(corrupt)
    digits = [tag >> 2, tag & 3]
    for b in data + [check]:
        digits.extend((b >> n) & 3 for n in (6, 4, 2, 0))
    counts = [d + 1 for d in digits]
    return counts + [6 - sum(counts[i::2]) % 2 for i in range(2)]


def malformed_counts(k, counts):
    # All deliberately malformed frames still return both wires to zero.
    if k == 1:                       # missing second end burst
        return bursts(9, [])[:-1]  # B already low
    if k == 3:                       # bad second end count
        counts[-1] -= 2
        return counts
    if k == 5:                       # extra bursts
        return counts + [2, 2]
    if k == 7:                       # no end bursts
        return counts[:-2] + [counts[-2] - 2, counts[-1] - 2]
    # Generate invalid lengths with a *correct* CRC residue. A digit
    # stream of zeros leaves only the shifted initial state to transmit.
    n = {9: 4, 11: 8, 13: 66}[k]
    c = 255
    for _ in range(4 + 2 * (n - 4)):
        c = ((c << 1) ^ (29 if c & 128 else 0)) & 255
    body = [1] * (n - 4) + [1 + ((c >> j) & 3) for j in (6, 4, 2, 0)]
    return body + [6 - sum(body[i::2]) % 2 for i in range(2)]


def generate(mode, timing, seed):
    rng = random.Random(seed)
    assert crc([9]) == 0x31 and crc([49, 50, 51]) == 0x9d
    assert bursts(9, []) == [3, 2, 1, 4, 1, 2, 5, 6]
    items = []
    changes = [(0, 0)]
    t = level = 0
    scale = {"fast": .97, "slow": 1.03, "nominal": 1}.get(timing, rng.uniform(.97, 1.03))
    for k in range(1 if mode == "example" else 16):
        tag = k
        data = [rng.randrange(256) for _ in range(k % 15)]
        if mode == "example":
            tag, data = 9, []
        elif mode == "random":
            tag = rng.randrange(16)
            data = [rng.randrange(256) for _ in range(rng.randrange(15))]
        elif mode == "sweep":
            data = [(seed + 14 * k + i) % 256 for i in range(14)]
        elif mode == "empty":
            data = []
        elif mode in ("zeros", "ones"):
            tag = 0 if mode == "zeros" else 15
            data = [tag * 17] * 14
        corrupt = mode == "errors" and k % 3 == 1
        counts = bursts(tag, data, corrupt)
        if mode == "malformed" and k in (1, 3, 5, 7, 9, 11, 13):
            counts = malformed_counts(k, counts)
            corrupt = True
        if not corrupt:
            items.append({"msg": {"tag": tag, "data": data}, "bits": 4 + 8 * len(data)})
        for i, count in enumerate(counts):
            for j in range(count):
                first = i == j == 0
                if timing == "dense":
                    t += rng.randint(500, 530) if first else rng.choice([30, 30, 30, 31, 32, 39])
                    sample = t
                elif timing in ("min", "max", "wide"):
                    interval = {"min": 30, "max": 150, "wide": rng.randint(30, 150)}[timing]
                    if first:
                        interval = 500 if timing == "min" else 2500
                    t += interval
                    sample = t
                else:
                    gap = {"fast": 1000, "slow": 2500}.get(timing, rng.randint(1000, 2500))
                    t += scale * (gap if first else 50)
                    sample = round(t) + (0 if timing == "nominal" else rng.randint(-2, 2))
                level ^= 1 << (i % 2)
                changes.append((sample, level))
        assert level == 0
    changes.append((sample + 1, 0))
    return changes, items


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",
                        choices="example lengths random empty zeros ones errors malformed sweep".split())
    parser.add_argument("timing", choices="nominal jitter fast slow min max wide dense".split())
    parser.add_argument("--seed", type=int, default=707)
    args = parser.parse_args()
    changes, items = generate(args.mode, args.timing, args.seed)
    here = Path(__file__).parent
    (here / "signal.txt").write_text("".join(f"{t} {v << 16:x}\n" for t, v in changes))
    (here / "messages.json").write_text(json.dumps(items) + "\n")
