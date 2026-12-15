"""Make SIGNAL.txt and MSGS.json beside this file for run_receive.py."""

import json
import random
import sys
from pathlib import Path


def case(name):
    if name == "direct":
        patterns = [1 << i for i in range(8)] + [0xCF, 0x06, 0x55, 0xAA]
        return 1000, patterns, [25000] * 12, [0] * 11
    if name == "repeat":
        return 1000, [0xFF] * 16, [25000 + i for i in range(16)], [50] * 15
    if name == "long":
        patterns = [0x80, 0x01, 0x01, 0xF0, 0x0F, 0x55, 0xAA, 0xFF] * 2
        return 5000, patterns, [100000] * 16, [2500] * 15
    if name == "mixed":
        rng = random.Random(721)
        patterns = [0xFF] + [rng.randint(1, 255) for _ in range(14)]
        patterns[5] = patterns[4]
        holds = [rng.randint(25000, 100000) for _ in patterns]
        gaps = [rng.randint(50, 2500) if i % 2 == 0 or a == b else 0
                for i, (a, b) in enumerate(zip(patterns, patterns[1:]))]
        return rng.randint(1000, 5000), patterns, holds, gaps
    raise SystemExit("choose direct, repeat, long or mixed")


def generate(name):
    clock, patterns, holds, gaps = case(name)
    # Runner bit positions in segment order, a through dp.
    pins = [16, 17, 18, 19, 23, 0, 1, 2]
    lines = ["0 0"]
    for i, pattern in enumerate(patterns):
        wires = sum(1 << pin for bit, pin in enumerate(pins) if pattern & (1 << bit))
        lines.append(f"{clock} {wires:x}")
        clock += holds[i]
        if i < len(gaps) and gaps[i]:
            lines.append(f"{clock} 0")
            clock += gaps[i]
    lines.extend([f"{clock} 0", f"{clock + 50} 0"])
    here = Path(__file__).resolve().parent
    (here / "SIGNAL.txt").write_text("\n".join(lines) + "\n")
    messages = [{"msg": p, "bits": 8} for p in patterns]
    (here / "MSGS.json").write_text(json.dumps(messages) + "\n")


if __name__ == "__main__":
    generate(sys.argv[1])
