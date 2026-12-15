"""Build QUARUN inputs for stranger/kit/run_receive.py.

Run 'python3 stranger/f04a/sender.py mixed' from the repository root.
Files signal.txt and msgs.json go next to this script.
"""

import argparse
import json
import random
from pathlib import Path

WINDOWS = [(43, 57), (91, 109), (139, 161), (187, 213)]
DATA = 1 << 16


def crc8(payload):
    crc = 0
    for byte in payload:
        crc ^= byte
        for _ in range(8):
            crc = ((crc << 1) ^ (0x2F if crc & 128 else 0)) & 255
    return crc


def frame(payload, corrupt=False):
    units = [4, 4]
    for byte in [*payload, crc8(payload) ^ int(corrupt)]:
        for shift in (6, 4, 2, 0):
            u = 1 + ((byte >> shift) & 3)
            units.append(u)
            if u == 4:
                units.append(1)
    units.extend([4, 4])
    if len(units) % 2 == 0:
        units.append(1)
    return units


def durations(units, mode, rng):
    # For the rate tests, move edges, preserving a shared time base.
    rate = {"fast": 0.97, "slow": 1.03}.get(mode, 1.0)
    phase = rng.random()
    last = round(phase)
    for u in units:
        lo, hi = WINDOWS[u - 1]
        phase += u * 50 * rate
        edge = round(phase) + rng.randint(-2, 2)
        if mode == "min":
            n = lo
        elif mode == "max":
            n = hi
        elif mode == "mixed":
            n = rng.randint(lo, hi)
        elif mode == "nominal":
            n = 50 * u
        else:
            n = edge - last
        assert lo <= n <= hi
        yield n
        last = edge


def capture(messages, mode, rng):
    runs = [1500 if mode == "nominal" else 1000]
    for payload in messages:
        runs.extend(durations(frame(payload), mode, rng))
        runs.append(600 if mode in ("min", "max") else rng.randint(1000, 2700))
    return runs


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["nominal", "min", "max", "mixed", "fast", "slow"])
    parser.add_argument("--seed", type=int, default=404)
    args = parser.parse_args()
    rng = random.Random(args.seed)
    messages = [[242], [1, 2, 3]]
    if args.mode != "nominal":
        messages += [[0] * 16, [255] * 16, [0x55] * 16, [0xAA] * 16]
        messages += [[rng.randrange(256) for _ in range(n)] for n in range(2, 12)]
    runs = capture(messages, args.mode, rng)
    here = Path(__file__).resolve().parent
    with (here / "signal.txt").open("w") as f:
        t = 0
        for i, n in enumerate(runs):
            print(t, format((i % 2) * DATA, "x"), file=f)
            t += n
        print(t, 0, file=f)
    items = [{"msg": m, "bits": 8 * len(m)} for m in messages]
    (here / "msgs.json").write_text(json.dumps(items) + "\n")


if __name__ == "__main__":
    main()
