"""Generate local run_receive.py inputs for the extended RC-5 receiver."""

import json
import os
import random

HERE = os.path.dirname(os.path.abspath(__file__))
IDLE = 1 << 16


def edges(start, period, message, offsets):
    """Half-bit grid in core clocks. Only burst ends move off the grid."""
    command = message["command"]
    bits = (f"1{int(command < 64)}{message['toggle']}"
            f"{message['address']:05b}{command % 64:06b}")
    halves = "".join("10" if bit == "1" else "01" for bit in bits)
    previous = "1"
    for i, level in enumerate(halves + "1"):
        if level != previous:
            offset = next(offsets) if level == "1" else 0
            clock = start + round(period * (32 * i + offset) / 64)
            yield clock, IDLE if level == "1" else 0
            previous = level


def generate(name, start, frames):
    rng = random.Random(5)
    changes = [(0, IDLE)]
    items = []
    for address, command, toggle, period, pattern in frames:
        msg = dict(address=address, command=command, toggle=toggle)
        items.append(dict(msg=msg, bits=13))
        offsets = (pattern[i % len(pattern)] if pattern else rng.uniform(-5, 6)
                   for i in range(14))
        changes.extend(edges(start, period, msg, offsets))
        end = start + 14 * period
        start += 64 * period
    changes.append((end + 12_000, IDLE))
    with open(os.path.join(HERE, name + ".txt"), "w") as signal:
        for clock, value in changes:
            print(clock, f"{value:x}", file=signal)
    with open(os.path.join(HERE, name + ".json"), "w") as messages:
        json.dump(items, messages, indent=2)
        messages.write("\n")


if __name__ == "__main__":
    # Rows give address, command, toggle, clocks per bit and burst-end
    # offsets in carrier periods (empty for independent random offsets).
    generate("mixed", 10_000, [
        (0, 0, 0, 80_000, [6, -5]),
        (31, 63, 1, 97_800, [6]),
        (31, 63, 1, 80_000, [-5]),
        (21, 85, 0, 80_000, [6]),
        (5, 70, 1, 88_900, []),
        (0, 64, 0, 97_800, [-5, 6]),
        (31, 127, 1, 91_237, []),
    ])
    generate("corners", 500_000, [
        (31, 127, 1, 80_000, [-5]),
        (10, 42, 0, 97_800, [6]),
        (21, 85, 1, 97_800, [6]),
        (21, 85, 1, 80_000, [-5]),
        (21, 85, 1, 80_000, [6]),
        (0, 64, 0, 97_800, [-5]),
        (18, 62, 1, 84_013, []),
    ])
