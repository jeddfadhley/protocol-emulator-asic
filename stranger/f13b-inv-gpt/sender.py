"""Independent WEAVE-8 test signal generator for the receive kit."""

import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def encode(n):
    a, b, c, d = map(int, f"{n:04b}")
    return [a, b, c, d, a ^ b ^ c, a ^ b ^ d, a ^ c ^ d, b ^ c ^ d]


def frame(msg, corrupt=None):
    words = [encode(len(msg) - 1)]
    for byte in msg:
        words += [encode(byte >> 4), encode(byte & 15)]
    if corrupt:
        for i, w in enumerate(words):
            w[corrupt(i)] ^= 1
    return words[0] + [b for plane in zip(*words[1:]) for b in plane]


def signal(messages, mode, rng):
    # Record single-wire transitions. Each time has only one change.
    changes = {}
    last = 0
    rate = {"fast": .97, "slow": 1.03, "example": 1}.get(mode, rng.uniform(.97, 1.03))
    origin = 50

    def time(k):
        jitter = 0 if mode == "example" else rng.randint(-2, 2)
        return round(origin + k * 25 * rate) + jitter

    for index, msg in enumerate(messages):
        corrupt = None if mode in ("example", "clean") else lambda i: (i + index) % 8
        bits = frame(msg, corrupt)
        if mode in ("min", "max", "mix", "long"):
            first = last + (70000 if mode == "long" else 150)
            edges = [first]
            for _ in bits[1:]:
                step = {"min": 38, "max": 62}.get(mode, rng.randint(38, 62))
                edges.append(edges[-1] + step)
            data = [t - 11 if i % 2 == 0 else edges[i - 1] + 11
                    for i, t in enumerate(edges)] + [edges[-1] + 11]
        else:
            edges = [time(2 * i) for i in range(len(bits))]
            data = [time(2 * i - 1) for i in range(len(bits) + 1)]
            origin += (50 * (len(bits) - 1) + rng.randint(300, 750)) * rate
        last = edges[-1]
        for t in edges:
            changes[t] = 1
        prev = 0
        for t, bit in zip(data, bits + [0]):
            if bit != prev:
                changes[t] = 2
            prev = bit
    return changes, last + 150


def write_files(messages, changes, length):
    with (HERE / "signal.txt").open("w") as out:
        print("0 0", file=out)
        state = 0
        for t in sorted(changes):
            state ^= changes[t]
            print(t, f"{state << 16:x}", file=out)
        print(length, f"{state << 16:x}", file=out)
    with (HERE / "msgs.json").open("w") as out:
        json.dump([dict(msg=m, bits=8 * len(m)) for m in messages], out)


if __name__ == "__main__":
    mode = sys.argv[1]
    rng = random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 13)
    messages = [[rng.randrange(256) for _ in range(n)] for n in range(1, 17)]
    if mode == "example":
        messages = [[92]]
    elif mode == "long":
        messages = [[0], [255]]
    elif mode == "full":
        messages = [list(range(n, n + 16)) for n in range(0, 256, 16)]
    write_files(messages, *signal(messages, mode, rng))
