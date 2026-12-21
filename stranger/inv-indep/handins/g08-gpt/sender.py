"""Generate Trailheads input and expectations for stranger/kit/run_receive.py."""

from itertools import groupby
import json
from pathlib import Path
import random
import sys


HERE = Path(__file__).parent
EXAMPLE = [2, 3, 3, 11, 10, 9]


def fields(msg):
    codes = ""
    anchors = ""
    first = 0
    for i, (a, b) in enumerate(zip(msg, msg[1:])):
        delta = b - a
        if abs(delta) < 2:
            codes += f"{delta+1:02b}"
        else:
            codes += "11"
            anchors += f"{msg[first if len(anchors) % 8 == 0 else i]:04b}"
            first = i + 1
    anchors += f"{msg[first if len(anchors) % 8 == 0 else -1]:04b}"
    return codes + anchors


def encode(data):
    bits = data + str(data.count("1") % 2) + "1"
    return "1110" + "".join("10" if b == "0" else "01" for b in bits)


def messages(rng):
    yield EXAMPLE
    yield [0] * 6
    yield [15, 14, 13, 12, 11, 10]
    yield [0, 1, 2, 3, 4, 5]
    yield [0, 15, 0, 15, 0, 15]
    yield [15, 0, 1, 2, 3, 4]
    yield [2, 0, 1, 0, 2, 3]
    yield [10, 11, 0, 15, 14, 12]
    for _ in range(8):
        yield [rng.randrange(16) for _ in range(6)]


def runs(halves, mode, rng):
    rate = {"fast": 98, "slow": 102, "nominal": 100}.get(mode, rng.uniform(98, 102))
    ideal = last = 0
    for level, group in groupby(halves):
        n = len(list(group))
        ideal += n * rate
        edge = round(ideal) + (0 if mode == "nominal" else rng.randint(-2, 2))
        lo, hi = [(94, 106), (192, 208), (290, 310)][n - 1]
        w = {"min": lo, "max": hi, "local": rng.randint(lo, hi)}.get(mode, edge - last)
        yield int(level), w
        last = edge


def generate(mode, seed):
    rng = random.Random(seed)
    msgs = list(messages(rng))
    assert fields(EXAMPLE) == "100111000000101001"
    if mode == "nominal":
        msgs = [EXAMPLE]
    t = 2000 if mode == "nominal" else 1
    with (HERE / "signal.txt").open("w") as f:
        print(0, 0, file=f)
        for msg in msgs:
            for level, width in runs(encode(fields(msg)), mode, rng):
                print(t, "10000" if level else "0", file=f)
                t += width
            print(t, 0, file=f)
            t += (rng.randint(1956, 12000) if mode == "random" else
                  2000 if mode == "nominal" else 1956)
        print(t, 0, file=f)
    (HERE / "msgs.json").write_text(json.dumps([dict(msg=m, bits=24) for m in msgs]))


if __name__ == "__main__":
    generate(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 2026)
