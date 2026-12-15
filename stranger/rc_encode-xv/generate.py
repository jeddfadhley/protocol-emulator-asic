"""Generate deterministic EV1527 input files for stranger/kit/run_receive.py."""

import json
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
# Address, data, clocks per T, high stretch in twentieths of T (None for
# random), extra idle clocks after the sync. One clock is 20 ns.
CASES = {
    "corners": (1000, [
        (0x00000, 0x0, 20000, 1, 0),
        (0xFFFFF, 0xF, 15000, -1, 0),
        (0x3C5F1, 0x9, 17500, 0, 0),
    ]),
    "repeat": (50000, [
        (0xA5C31, 0x2, 15000, 1, 0),
        (0xA5C31, 0x2, 15000, -1, 200000),
        (0x5A3CE, 0xD, 20000, -1, 71893),
        (0x80001, 0x4, 16873, None, 0),
    ]),
}


def generate(name, idle, words):
    rng = random.Random(1527)
    edges = [(0, 0)]
    messages = []
    t = idle
    for address, data, unit, stretch, gap in words:
        messages.append({"msg": {"address": address, "data": data}, "bits": 24})
        bits = [(address >> i) & 1 for i in range(20)]
        bits += [(data >> i) & 1 for i in range(4)]
        for i, bit in enumerate(bits + [0]):  # sync also starts with 1T high
            if stretch is None:
                skew = rng.randint(-(unit // 20), unit // 20)
                rise, fall = rng.randint(-25, 25), rng.randint(-25, 25)
            else:
                skew = stretch * unit // 20
                rise, fall = -25 * stretch, 25 * stretch
            if len(edges) == 1:
                # Keep the exact prescribed initial idle and first pulse width.
                t -= rise
            edges.append((t + rise, 1 << 16))
            edges.append((t + (3 if bit else 1) * unit + skew + fall, 0))
            t += (32 if i == 24 else 4) * unit
        t += gap
    edges.append((t, 0))
    (HERE / f"{name}.txt").write_text("".join(f"{c} {v:x}\n" for c, v in edges))
    (HERE / f"{name}.json").write_text(json.dumps(messages, indent=2) + "\n")


if __name__ == "__main__":
    for case, args in CASES.items():
        generate(case, *args)
