"""Generate PJDL mode 1 fixtures for stranger/kit/run_receive.py."""

import argparse
import json
from pathlib import Path
import random


def cases(name, rng):
    # Payload, duration scale, additional idle clocks, jitter pattern.
    if name == "basic":
        yield [1, 255, 0, 170], 1.0, 0, "none"
        yield [0], 0.985, 0, "late"
        yield [255], 1.015, 25000, "early"
    elif name == "limits":
        for scale in (0.985, 1.015):
            for jitter in ("early", "late"):
                yield [0, 0, 255, 255, 85, 170, 1, 128], scale, 0, jitter
        yield [255] * 50, 0.985, 0, "late"
        yield [0] * 50, 1.015, 25000, "early"
    elif name == "mixed":
        for size in (1, 2, 7, 50, 3, 1, 13):
            yield ([rng.randrange(256) for _ in range(size)],
                   rng.uniform(0.985, 1.015), rng.randint(0, 25000), "random")


def generate(name, seed):
    rng = random.Random(seed)
    changes = [(0, 0)]
    msgs = []
    t = 0.0

    for msg, scale, extra, jitter in cases(name, rng):
        msgs.append({"msg": msg, "bits": 8 * len(msg)})
        t += 25600 * scale + extra

        def symbol(level, clocks, pad_fall=False):
            nonlocal t
            if level != changes[-1][1]:
                # Move the reference fall opposite to data transitions
                # for the earliest/latest sampling relative to those edges.
                offset = 0
                if jitter == "random":
                    offset = rng.randint(-50, 50)
                elif jitter in ("early", "late"):
                    offset = 50 if (jitter == "late") == pad_fall else -50
                changes.append((round(t) + offset, level))
            t += clocks * scale

        for byte in [None] * 3 + msg:
            symbol(1, 5800)
            symbol(0, 2200, pad_fall=True)
            if byte is not None:
                for bit in range(8):
                    symbol((byte >> bit) & 1, 2200)
        symbol(0, 0)

    # Leave only a short idle tail to test finalization after playback.
    changes.append((round(t) + 100, 0))
    folder = Path(__file__).resolve().parent
    with (folder / (name + ".txt")).open("w") as signal:
        for clock, level in changes:
            signal.write(f"{clock} {level << 16:x}\n")
    (folder / (name + ".json")).write_text(json.dumps(msgs) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", choices=("basic", "limits", "mixed"))
    parser.add_argument("--seed", type=int, default=1926)
    args = parser.parse_args()
    generate(args.name, args.seed)
