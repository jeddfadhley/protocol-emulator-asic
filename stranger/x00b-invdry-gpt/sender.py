"""Write a SIGNAL.txt and MSGS.json pair for stranger/kit/run_receive.py.

Run from this directory with python3 sender.py CASE [--seed N].
For negative cases the expected output is [] (whole capture rejected).
"""

import argparse
import json
import random


def crc8(frame):
    c = 0xff
    for byte in frame:
        c ^= byte
        for _ in range(8):
            c = ((c << 1) ^ (0x9b if c & 0x80 else 0)) & 255
    return c


def runs(msg, gap, corrupt=False):
    data = msg["data"]
    frame = [msg["tag"] * 16 + len(data)] + data
    frame.append(crc8(frame) ^ int(corrupt))
    widths = [240]
    k = 0
    for byte in frame:
        for shift in reversed(range(8)):
            widths.append(80 if byte & (1 << shift) else 40)
            widths.append(40 * (1 + k % 3))
            k += 1
    return widths + [gap]


WINDOWS = {40: (30, 50), 80: (68, 92), 120: (108, 132), 240: (220, 260)}
GOOD = ("example", "idle", "fast", "slow", "random", "min", "max", "windows",
        "full", "empty", "long")
BAD = ("crc", "sequence", "truncated", "cut-low", "gap", "glitch", "extra",
       "overlong", "late-crc", "last-tock",
       "short-start", "long-start", "short-one", "long-one", "short-zero",
       "long-zero", "short-tock1", "long-tock1", "short-tock2", "long-tock2",
       "short-tock3", "long-tock3")


def generate(case, seed):
    rng = random.Random(seed)
    assert crc8(b"123456789") == 0xda and crc8([0x91, 0xa5]) == 0x46
    example = {"tag": 9, "data": [165]}
    assert sum(runs(example, 0)) == 3520
    if case == "idle":
        return [1200], []
    if case in BAD or case == "example":
        widths = runs(example, 1000, corrupt=case == "crc")
        if case == "sequence":
            widths[6] = 80
        elif case == "truncated":
            widths = widths[:-4]
            widths[-1] = 1000
        elif case == "cut-low":
            widths.pop()
        elif case == "last-tock":
            widths[-2] = 40
        elif case == "late-crc":
            widths.extend(runs(example, 1000, corrupt=True))
        elif case == "gap":
            widths[-1] = 899
            widths.extend(runs(example, 1000))
        elif case == "glitch":
            widths[1:2] = [1, 1, 78]
        elif case == "extra":
            widths[-1:] = [40, 40, 1000]
        elif case == "overlong":
            widths[0] += 65536
        elif "-" in case:
            side, kind = case.split("-")
            i = dict(start=0, one=1, zero=3, tock1=2, tock2=4, tock3=6)[kind]
            lo, hi = WINDOWS[widths[i]]
            widths[i] = lo - 1 if side == "short" else hi + 1
        return [1] + widths, [example] if case == "example" else []

    messages, widths = [], []
    lengths = list(range(16))
    rng.shuffle(lengths)
    for tag, length in enumerate(lengths):
        n = {"full": 15, "empty": 0}.get(case, length)
        data = [rng.randrange(256) for _ in range(n)]
        if case == "full":
            data = [0 if tag % 2 == 0 else 255] * n
        msg = {"tag": tag, "data": data}
        messages.append(msg)
        gap = 1000 if case != "random" else rng.randint(1000, 4000)
        if case == "long" and tag == 4:
            gap = 131073
        widths.extend(runs(msg, gap))

    if case in ("min", "max", "windows"):
        for i, width in enumerate(widths):
            if width >= 1000:
                widths[i] = 900
            else:
                lo, hi = WINDOWS[width]
                widths[i] = {"min": lo, "max": hi, "windows": rng.randint(lo, hi)}[case]
    elif case in ("fast", "slow", "random"):
        scale = {"fast": 0.95, "slow": 1.05, "random": rng.uniform(.95, 1.05)}[case]
        t = prev = 0
        for i, width in enumerate(widths):
            t += width
            jitter = rng.randint(-2, 2) if case == "random" else (2 if i % 2 else -2)
            edge = round(scale * t) + jitter
            widths[i] = edge - prev
            prev = edge
    return [10] + widths, messages


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=GOOD + BAD)
    parser.add_argument("--seed", type=int, default=171)
    args = parser.parse_args()
    widths, messages = generate(args.case, args.seed)
    with open("SIGNAL.txt", "w") as signal:
        t = 0
        for i, width in enumerate(widths):
            level = "0" if i % 2 else "10000"
            print(t, level, file=signal)
            t += width
        print(t, level, file=signal)
    with open("MSGS.json", "w") as expected:
        json.dump([{"msg": m, "bits": 8 + 8 * len(m["data"])} for m in messages], expected)


if __name__ == "__main__":
    main()
