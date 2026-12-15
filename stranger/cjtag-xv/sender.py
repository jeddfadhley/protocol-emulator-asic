"""Generate local run_receive.py inputs from TASK.md. Run from any directory."""

import argparse
import json
import os
import random


def scans(case, rng):
    if case == "single":
        return [("DR", 5, 19)]
    if case == "stream":
        return [("DR", 1, rng.randrange(2)) for _ in range(600)]
    if case == "widths":
        widths = ([("DR", n) for n in range(1, 129)] +
                  [("IR", n) for n in range(2, 33)])
        rng.shuffle(widths)
    else:
        widths = [("DR", 1), ("IR", 2), ("IR", 32), ("DR", 128),
                  ("DR", 5), ("DR", 15), ("IR", 16), ("DR", 17),
                  ("IR", 31), ("DR", 32), ("DR", 33), ("IR", 17),
                  ("DR", 63), ("DR", 64), ("DR", 65), ("DR", 127)]
    messages = []
    for i, (reg, n) in enumerate(widths):
        value = rng.getrandbits(n)
        if case == "mixed":
            if i in (0, 3, 6):
                value = (1 << n) - 1
            if i in (1, 9):
                value = 0
            if i == 4:
                value = 19
        messages.append((reg, n, value))
    return messages


def generate(messages, timing, rng):
    def choose(low, high):
        if timing in ("fast", "fast-late"):
            return low
        if timing == "slow":
            return high
        return rng.randint(low, high)

    def half():
        return choose(20, 30)

    def data_delay():
        return 10 if timing == "fast-late" else choose(1, 10)

    changes = [(0, 2)]
    clock = choose(1000, 2000)
    data = 1

    def escape(edges):
        nonlocal clock, data
        changes.append((clock, 1 | data << 1))
        for _ in range(edges):
            clock += half()
            data ^= 1
            changes.append((clock, 1 | data << 1))
        clock += half()
        changes.append((clock, data << 1))

    def cycle(level, extra_low=0):
        nonlocal clock, data
        if data != level:
            data = level
            changes.append((clock + data_delay(), data << 1))
        clock += half() + extra_low
        changes.append((clock, 1 | data << 1))
        clock += half()
        changes.append((clock, data << 1))

    def packet(tms, tdi=None, extra_low=0):
        cycle(rng.randrange(2) if tdi is None else 1 - tdi, extra_low)
        cycle(tms)
        cycle(rng.randrange(2))

    escape(9 if timing == "random" else choose(8, 10))
    clock += half()
    escape(6)
    for bit in (0, 0, 1, 1, 0, 0, 0, 1, 0, 0, 1, 0):
        cycle(bit)
    for _ in range(choose(5, 8)):
        packet(1)
    for _ in range(choose(1, 4)):
        packet(0)
    for i, (reg, n, value) in enumerate(messages):
        packet(1, extra_low=choose(0, 1000) if i else 0)
        if reg == "IR":
            packet(1)
        packet(0)
        packet(0)
        for k in range(n):
            packet(int(k == n - 1), (value >> k) & 1)
        packet(1)
        for _ in range(choose(int(i == len(messages) - 1), 4)):
            packet(0)
    if not data:
        changes.append((clock + data_delay(), 2))
    changes.append((clock + 20, 2))
    return changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=["single", "mixed", "widths", "stream"])
    parser.add_argument("timing", choices=["fast", "fast-late", "slow", "random"])
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()
    rng = random.Random(args.seed)
    messages = scans(args.case, rng)
    signal = generate(messages, args.timing, rng)
    prefix = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          args.case + "-" + args.timing)
    with open(prefix + ".txt", "w") as f:
        for clock, value in signal:
            f.write(f"{clock} {value << 16:x}\n")
    with open(prefix + ".json", "w") as f:
        json.dump([{"msg": {"reg": reg, "bits": n, "tdi": value}, "bits": n + 1}
                   for reg, n, value in messages], f)


if __name__ == "__main__":
    main()
