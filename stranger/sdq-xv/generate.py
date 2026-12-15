"""Make local inputs for stranger/kit/run_receive.py, in this directory."""

import argparse
import json
import random
from pathlib import Path


def cases(suite, rng):
    # Message, break low, recovery, cell, one low, zero low, following idle.
    # Pulse widths are in 50 MHz clocks.
    if suite == "example":
        yield [116, 0, 2, 31], 700, 175, 508, 100, 365, 0
    elif suite == "corners":
        for cell, ones, zeros in [(460, (55, 115), (285, 368)),
                                  (560, (67, 140), (347, 448))]:
            for one in ones:
                for zero in zeros:
                    for brk, recovery, gap in [(650, 125, 750), (800, 250, 3000)]:
                        yield [0x55, 0xaa], brk, recovery, cell, one, zero, gap
        yield [0] * 32, 650, 125, 460, 55, 368, 750
        yield [255] * 32, 800, 250, 560, 67, 448, 0
    elif suite == "short":
        # 650 + 125 + 8*460 + 750 = 5205. The step mod 8 visits all tick phases.
        for byte in [0, 255, 1, 128, 0x55, 0xaa, 0xfe, 0x7f]:
            for _ in range(8):
                yield [byte], 650, 125, 460, 55, 368, 750
    else:
        lengths = list(range(1, 33))
        rng.shuffle(lengths)
        payload = list(range(256)) + [rng.randrange(256) for _ in range(sum(lengths) - 256)]
        rng.shuffle(payload)
        for size in lengths:
            msg, payload = payload[:size], payload[size:]
            cell = rng.randint(470, 550)
            # Leave room for independent +/-5 clock movement of both edges.
            one = rng.randint(round(0.16 * cell), round(0.21 * cell))
            zero = rng.randint(round(0.66 * cell), round(0.76 * cell))
            yield (msg, rng.randint(660, 790), rng.randint(135, 240),
                   cell, one, zero, rng.randint(760, 2990))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", choices=("example", "corners", "short", "jitter"))
    args = parser.parse_args()
    rng = random.Random(26100)
    messages = []
    edges = [(0, 1)]
    t = 16
    for msg, brk, recovery, cell, one, zero, gap in cases(args.suite, rng):
        messages.append({"msg": msg, "bits": 8 * len(msg)})
        edges.extend([(t, 0), (t + brk, 1)])
        t += brk + recovery
        for byte in msg:
            for shift in range(8):
                low = one if (byte >> shift) & 1 else zero
                edges.extend([(t, 0), (t + low, 1)])
                t += cell
        t += gap
    if args.suite == "jitter":
        edges[1:] = [(c + rng.randint(-5, 5), v) for c, v in edges[1:]]
    edges.append((t, 1))
    here = Path(__file__).resolve().parent
    with (here / "signal.txt").open("w") as signal:
        for clock, level in edges:
            print(clock, format(level << 16, "x"), file=signal)
    (here / "msgs.json").write_text(json.dumps(messages) + "\n")


if __name__ == "__main__":
    main()
