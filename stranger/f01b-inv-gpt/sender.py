"""Write a test capture and expected messages for stranger/kit/run_receive.py.

Run from the repository root with python3 stranger/f01b/sender.py CASE.
"""
import argparse
import binascii
import json
from pathlib import Path
import random

HERE = Path(__file__).resolve().parent
PATTERNS = ("LSSL", "LSLS", "SLSL", "SLLS")


def frame(data):
    crc = binascii.crc_hqx(b"".join(w.to_bytes(2, "big") for w in data), 0xFFFF)
    pairs = (w >> shift & 3 for w in [*data, crc] for shift in range(14, -1, -2))
    return "LLSS" + "".join(PATTERNS[p] for p in pairs) + "SSLG"


def messages(case, rng):
    if case == "example":
        return [[0x1234]]
    if case == "maximum":
        return [[rng.randrange(65536) for _ in range(8)] for _ in range(16)]
    if case == "random":
        return [[rng.randrange(65536) for _ in range(rng.randint(1, 8))]
                for _ in range(rng.randint(8, 16))]
    return [[0x1234], [0, 65535], [0x5555, 0xAAAA, 0x1B1B]] + [
        [rng.randrange(65536) for _ in range(n)] for n in range(4, 9)
    ]


def widths(data, case, rng):
    runs = frame(data)
    if case in ("min", "max", "sweep", "maximum"):
        indices = {"S": 0, "L": 0}
        for c in runs:
            if c == "G":
                yield 160
            else:
                i = indices[c]
                indices[c] += 1
                offset = {"min": 0, "max": 14, "sweep": i % 15,
                          "maximum": rng.randint(0, 14)}[case]
                yield (33 if c == "S" else 53) + offset
        return

    rate = {"example": 1, "fast": 0.97, "slow": 1.03}.get(case, rng.uniform(.97, 1.03))
    gap = 10 if case == "example" else rng.randint(10, 50)
    t = last = 0
    for i, c in enumerate(runs):
        t += {"S": 40, "L": 60, "G": 20 * gap}[c] * rate
        jitter = 0
        if case in ("fast", "slow"):
            jitter = 2 if (i // 2) % 2 else -2
        if case == "random":
            jitter = rng.uniform(-2, 2)
        edge = round(t + jitter)
        yield edge - last
        last = edge


def write_capture(data, lengths):
    with (HERE / "signal.txt").open("w") as f:
        print(0, "10000", file=f)
        t = 1
        for i, n in enumerate(lengths):
            print(t, "10000" if i % 2 else "0", file=f)
            t += n
        print(t, "10000", file=f)
    items = [{"msg": msg, "bits": 16 * len(msg)} for msg in data]
    (HERE / "msgs.json").write_text(json.dumps(items) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices="example random fast slow min max sweep maximum".split())
    parser.add_argument("--seed", type=int, default=401)
    args = parser.parse_args()
    rng = random.Random(args.seed)
    data = messages(args.case, rng)
    write_capture(data, (n for msg in data for n in widths(msg, args.case, rng)))
