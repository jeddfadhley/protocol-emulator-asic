"""Create runner inputs next to this script. Run with fast, slow, mixed, edge or ring."""

import json
import os
import random
import sys


def cases(mode, rng):
    if mode == "edge":
        for i in range(8):
            yield "read", 1 << (i % 7), 1 << i
        return
    if mode == "ring":
        for i in range(513):
            yield "read", i % 128, rng.randrange(256)
        return

    yield "read", 0, 0
    yield "read", 127, 255
    yield "write", 127, 0
    yield "erase", 0, None
    yield "read", 85, 0xAA
    yield "write", 0, 255
    yield "read", 42, 0x55
    yield "erase", 127, None
    if mode == "mixed":
        for op in ("erase", "write", "write", "read", "read", "write", "read"):
            yield op, rng.randrange(128), None if op == "erase" else rng.randrange(256)


def generate(mode, signal, expected):
    rng = random.Random(2506)

    def timing(lo, hi):
        if mode == "mixed":
            return rng.randint(lo, hi)
        return hi if mode == "slow" else lo

    def phase():
        return timing(250, 1000)

    # Time in 50 MHz clocks. Record complete pin levels at changes.
    t = 0
    levels = 6
    signal.write("0 60000\n")

    def edge(pin, level):
        nonlocal levels
        new = (levels & ~(1 << pin)) | (level << pin)
        if new != levels:
            levels = new
            signal.write(f"{t} {levels << 16:x}\n")

    items = []
    for op, addr, data in cases(mode, rng):
        msg = {"op": op, "addr": addr}
        if op != "erase":
            msg["data"] = data
        items.append({"msg": msg, "bits": {"read": 16, "write": 17, "erase": 9}[op]})

        command = [addr >> i & 1 for i in range(7)] + [int(op != "read")]
        if op == "write":
            command = [data >> i & 1 for i in range(8)] + command

        for i, bit in enumerate(command):
            low = phase() if i else timing(250, 5000) - int(len(items) > 1)
            change = timing(50, low - 50)
            t += change
            edge(1, bit)
            t += low - change
            edge(0, 1)
            t += phase()
            edge(0, 0)

        gap = phase()
        t += gap - 1
        edge(1, int(op != "write"))
        t += 1
        edge(2, 0)
        if op == "read":
            for i in range(8):
                low = phase()
                t += low if i == 0 else low - 1
                edge(0, 1)
                # Alternate the sampling-loop phase at maximum reply delay.
                high = 250 + (i % 2) if mode == "edge" else phase()
                delay = 100 if mode == "edge" else timing(25, 100)
                t += delay
                edge(1, data >> i & 1)
                t += high - delay
                edge(0, 0)
                t += 1                 # deliberately short hold
                edge(1, 1)
            t += phase() - 1
        else:
            t += timing(250000, 500000)
        edge(2, 1)
        t += 1
        edge(1, 1)

    signal.write(f"{t + 1} {levels << 16:x}\n")
    json.dump(items, expected, indent=2)


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode not in ("fast", "slow", "mixed", "edge", "ring"):
        raise SystemExit(__doc__)
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), mode)
    with open(base + ".txt", "w") as signal, open(base + ".json", "w") as expected:
        generate(mode, signal, expected)
