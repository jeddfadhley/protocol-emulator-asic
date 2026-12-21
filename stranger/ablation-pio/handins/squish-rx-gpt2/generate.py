"""Generate SQUISH input for run_receive.py, beside this script."""

import argparse
import json
from pathlib import Path
import random

HERE = Path(__file__).resolve().parent


def lengths(message):
    n = 12
    yield n
    for byte in message:
        for shift in reversed(range(8)):
            n += 1 if byte & (1 << shift) else -1
            yield n
            if n in (8, 16):
                n = 12
                yield n


def emit(messages, idle, jitter, gap, rng, lead=1, tail=250):
    t = 0
    level = idle << 16
    changes = [(0, level)]
    for index, message in enumerate(messages):
        t += (gap or rng.randint(250, 4000)) if index else lead
        level ^= 1 << 16
        changes.append((t, level))
        for n in lengths(message):
            dt = rng.choice((-1, 0, 1)) if jitter is None else jitter
            t += 5 * n + dt
            level ^= 1 << 16
            changes.append((t, level))
    changes.append((t + tail, level))
    return changes


def write(changes, messages):
    (HERE / "signal.txt").write_text("".join(f"{t} {v:x}\n" for t, v in changes))
    items = [dict(msg=m, bits=8 * len(m)) for m in messages]
    (HERE / "messages.json").write_text(json.dumps(items) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=["examples", "mixed", "all", "fast", "slow",
                                         "short", "random", "still"])
    parser.add_argument("--idle", type=int, choices=[0, 1], default=1)
    parser.add_argument("--jitter", type=int, choices=[-1, 0, 1])
    parser.add_argument("--gap", type=int, default=250, help="0 selects random gaps")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    rng = random.Random(args.seed)
    messages = {
        "examples": [[240], [180], [176, 0, 255]],
        "mixed": [[0], [255], [240], [180], [176, 0, 255], [0x55], [0xaa],
                  [7], [0x1f, 0xe0], list(range(16)), [128, 1], [0x33] * 15],
        "all": [list(range(i, i + 16)) for i in range(0, 256, 16)],
        "fast": [[0x15] + [0x55] * 15 for _ in range(16)],
        "slow": [[255] * 16 for _ in range(16)],
        "short": [[rng.randrange(256)] for _ in range(16)],
        "random": [[rng.randrange(256) for _ in range(i)] for i in range(1, 17)],
        "still": [],
    }[args.case]
    changes = emit(messages, args.idle, args.jitter, args.gap, rng)
    if args.case == "all" and args.jitter is None:
        observed = {(b - a, v >> 16) for (a, v), (b, _) in zip(changes[1:], changes[2:])}
        required = {(5 * n + dt, level) for n in range(8, 17)
                    for dt in (-1, 0, 1) for level in (0, 1)}
        print(f"Covered {len(required & observed)} of 54 spacing/polarity pairs")
    write(changes, messages)


if __name__ == "__main__":
    main()
