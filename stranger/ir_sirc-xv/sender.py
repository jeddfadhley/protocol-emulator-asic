"""Generate the local runner's SIRC input files next to this script."""

import json
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
HIGH = 1 << 16
US = 50


def message(bits, command, address, extended=None):
    msg = dict(bits=bits, command=command, address=address)
    if extended is not None:
        msg["extended"] = extended
    return msg


def generate(name, initial, frames):
    rng = random.Random(437)
    changes = [(0, HIGH)]
    items = []
    start = initial * US
    for msg, unit, mode in frames:
        items.append({"msg": msg, "bits": msg["bits"]})
        data = []
        for key, size in [("command", 7), ("address", 8 if msg["bits"] == 15 else 5),
                          ("extended", 8 if msg["bits"] == 20 else 0)]:
            data.extend((msg[key] >> i) & 1 for i in range(size))
        assert len(data) == msg["bits"]
        t = start
        for i, duration in enumerate([4] + [1 + b for b in data]):
            if mode == "random":
                error = rng.randint(-60 * US, 60 * US)
            elif mode == "close":  # stretch zeros, shorten ones
                error = (60 if duration == 1 else -60) * US
            elif mode == "alternate":
                error = (-60 if i % 2 else 60) * US
            else:
                error = mode * US
            changes.extend([(t, 0), (t + duration * unit + error, HIGH)])
            t += (duration + 1) * unit
        start += 75 * unit
        assert t < start
    changes.append((t, HIGH))  # stop recording at the end of the last space
    (HERE / (name + ".txt")).write_text("".join(f"{c} {v:x}\n" for c, v in changes))
    (HERE / (name + ".json")).write_text(json.dumps(items, indent=2) + "\n")


if __name__ == "__main__":
    example = message(20, 46, 9, 131)
    generate("mixed", 100, [
        (example, 600 * US, 0),
        (message(12, 0, 0), 570 * US, -60),
        (message(15, 127, 255), 630 * US, 60),
        (message(20, 127, 31, 255), 570 * US, 60),
        (message(12, 85, 21), 630 * US, "close"),
    ])
    generate("repeat", 2100, [
        (message(15, 42, 166), 570 * US, "close"),
        (example, 630 * US, "alternate"),
        (example, 29937, "random"),
        (example, 570 * US, "close"),
        (message(12, 127, 31), 630 * US, -60),
        (message(20, 0, 0, 0), 630 * US, 60),
    ])
