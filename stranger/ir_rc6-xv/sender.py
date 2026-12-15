"""Write SIGNAL.txt and MSGS.json next to this script for run_receive.py.

Run with one of the case names below. All generator times are in chip clocks.
"""

import json
from pathlib import Path
import random
import sys


def edges(toggle, address, command):
    """Send mark/space halves, then merge equal levels into physical runs."""
    units = [0] * 6 + [1] * 2

    def bit(value, width=1):
        units.extend([1 - value] * width)
        units.extend([value] * width)

    for value in (1, 0, 0, 0):
        bit(value)
    bit(toggle, 2)
    for byte in (address, command):
        for i in reversed(range(8)):
            bit((byte >> i) & 1)
    assert len(units) == 52
    units.append(1)
    return [(i, v) for i, v in enumerate(units) if v != units[i - 1]]


def generate(case):
    rng = random.Random(606)
    nominal = 50_000_000 * 16 / 36_000
    # toggle, address, command, clocks/t, stretch in carrier periods,
    # jitter pattern, idle clocks before frame
    cases = {
        "example": [(1, 4, 12, nominal, 0, "none", 1000)],
        "corners": [
            (0, 0x00, 0x00, 21550, 3, "short", 1000),
            (0, 0x00, 0x00, 22900, 3, "long", 350000),
            (1, 0xff, 0xff, 22900, 3, "long", 700000),
            (0, 0xaa, 0x55, 21550, 3, "long", 350000),
            (1, 0x55, 0xaa, 22900, 0, "short", 700000),
            (0, 0x80, 0x01, 21550, 0, "short", 350000),
        ],
        "varied": [
            (i % 2, rng.randrange(256), rng.randrange(256),
             rng.uniform(nominal * .97, nominal * 1.03), rng.uniform(0, 3),
             "random", rng.randint(350000, 700000))
            for i in range(8)
        ],
    }
    changes = [(0, 1)]
    expected = []
    for toggle, address, command, period, stretch, jitter, gap in cases[case]:
        msg = dict(toggle=toggle, address=address, command=command)
        expected.append(dict(msg=msg, bits=17))
        runs = edges(**msg)
        times = []
        for i, level in runs:
            if jitter == "random":
                error = rng.uniform(-.5, .5)
            elif jitter == "none":
                error = 0
            else:
                # Maximise or minimise every mark by alternating edge errors.
                error = (.5 if level else -.5) * (1 if jitter == "long" else -1)
            times.append(round((i + (stretch * level + error) / 16) * period))
        start = changes[-1][0] + gap - times[0]
        changes.extend((start + clock, level)
                       for clock, (_, level) in zip(times, runs))
    changes.append((changes[-1][0] + 1, 1))
    here = Path(__file__).resolve().parent
    (here / "SIGNAL.txt").write_text("".join(
        f"{clock} {level << 16:x}\n" for clock, level in changes))
    (here / "MSGS.json").write_text(json.dumps(expected, indent=2) + "\n")


if __name__ == "__main__":
    generate(sys.argv[1])
