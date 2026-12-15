"""Generate SIGNAL.txt and MSGS.json next to this file for run_receive.py."""

import argparse
import json
from pathlib import Path
import random


HERE = Path(__file__).resolve().parent
WIRE = dict(login="001", write="010", read="100", protect="110", disable="101")


def lsb(value, width):
    return [(value >> i) & 1 for i in range(width)]


def even(bits):
    return bits + [sum(bits) % 2]


def frame(msg):
    bits = [0] + even([int(c) for c in WIRE[msg["cmd"]]])
    if "addr" in msg:
        bits += even(lsb(msg["addr"], 4) + [0, 0])
    if "data" in msg:
        rows = [lsb(msg["data"] >> offset, 8) for offset in range(0, 32, 8)]
        for row in rows:
            bits += even(row)
        bits += [sum(col) % 2 for col in zip(*rows)] + [0]
    assert len(bits) == {"read": 12, "write": 57}.get(msg["cmd"], 50)
    return bits


def messages(case):
    if case == "reads":
        return [dict(cmd="read", addr=a) for a in range(16)]
    if case == "smoke":
        return [dict(cmd="read", addr=1), dict(cmd="write", addr=4, data=1611399183)]
    return [
        dict(cmd="read", addr=9),
        dict(cmd="read", addr=7),
        dict(cmd="disable", data=0xffffffff),
        dict(cmd="login", data=0),
        dict(cmd="protect", data=0x81037efa),
        dict(cmd="write", addr=15, data=0x01234567),
        dict(cmd="write", addr=0, data=0xfedcba98),
    ]


def signal(msgs, case, rng):
    # Slow and fast hold all the interval choices at their respective ends.
    # Mixed cases vary the zero durations around each frame's own pair.
    def choose(lo, hi):
        if case == "fast":
            return lo
        if case == "slow":
            return hi
        return rng.randint(lo, hi)

    period = 50_000_000 / ({"fast": 126250, "slow": 123750}.get(case, 125000))
    duty = {"fast": .40, "slow": .60}.get(case, .50)
    origin = choose(1200, 4000)
    fc = 0
    changes = [(0, 0)]

    def on(count):
        nonlocal fc
        for _ in range(count):
            start = origin + period * fc
            rise = rng.randint(-2, 2) if fc else 0
            fall = rng.randint(-2, 2)
            changes.append((round(start) + rise, 0x10000))
            changes.append((round(start + duty * period) + fall, 0))
            fc += 1

    on(choose(330, 600))
    for msg in msgs:
        fc += choose(50, 60)
        a, b = choose(17, 21), choose(18, 24)
        for bit in frame(msg):
            if bit:
                on(32)
            else:
                on(choose(max(17, a - 1), min(21, a + 1)))
                fc += choose(max(18, b - 1), min(24, b + 1))
        on(choose(330, 600))
    changes.append((round(origin + period * fc) + 2000, 0))
    return changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=["smoke", "fast", "slow", "mixed", "reads"])
    parser.add_argument("--seed", type=int, default=4305)
    args = parser.parse_args()
    msgs = messages(args.case)
    changes = signal(msgs, args.case, random.Random(args.seed))
    items = [dict(msg=m, bits=3 + 4 * ("addr" in m) + 32 * ("data" in m)) for m in msgs]
    (HERE / "MSGS.json").write_text(json.dumps(items, indent=2) + "\n")
    (HERE / "SIGNAL.txt").write_text("".join(f"{t} {v:x}\n" for t, v in changes))
    print(args.case, len(msgs), "messages,", changes[-1][0], "clocks")


if __name__ == "__main__":
    main()
