"""Generate HEXPAIR signal and expected messages for stranger/kit/run_receive.py."""

import argparse
import json
import random
from pathlib import Path


def check(symbols):
    c = 31
    for symbol in symbols:
        for bit in range(4, -1, -1):
            feedback = ((c >> 4) ^ (symbol >> bit)) & 1
            c = (c << 1) & 31
            if feedback:
                c ^= 5
    return c


def frame(symbols):
    return [0] + [p for code in [*symbols, check(symbols), 35] for p in divmod(code, 6)]


def pulses(positions, start, rng, mode):
    rate = {"fast": 0.97, "slow": 1.03, "nominal": 1}.get(mode, rng.uniform(.97, 1.03))
    if mode in ("lower", "upper", "mixed"):
        sign = -1 if mode == "lower" else 1
        t = start
        for i, pos in enumerate(positions):
            if i:
                k = 6 + pos - positions[i - 1]
                radius = 4*k + 6
                dt = rng.randint(-radius, radius) if mode == "mixed" else sign*radius
                t += 100*k + dt
            width = rng.randint(33, 47) if mode == "mixed" else 40 + sign*7
            yield t, width
    else:
        def jitter():
            return 0 if mode == "nominal" else rng.randint(-2, 2)
        for i, pos in enumerate(positions):
            grid = (600*i + 100*pos) * rate
            rise = round(grid) + jitter()
            fall = round(grid + 40*rate) + jitter()
            yield start + rise, fall - rise


def capture(messages, mode, seed):
    rng = random.Random(seed)
    result = []
    for symbols in messages:
        if mode in ("lower", "upper", "nominal"):
            start = result[-1][0] + 3000 if result else 1
        else:
            start = result[-1][0] + rng.randint(3002, 7500) if result else 55
        result.extend(pulses(frame(symbols), start, rng, mode))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["nominal", "fast", "slow", "random",
                                         "lower", "upper", "mixed", "max"])
    parser.add_argument("--seed", type=int, default=203)
    args = parser.parse_args()
    rng = random.Random(args.seed)
    assert check([7]) == 23 and check([7, 20]) == 15
    if args.mode == "nominal":
        msgs = [[7, 20], [7]]
    elif args.mode in ("lower", "upper"):
        msgs = [[30, 5, 30], list(range(16)), list(range(16, 32)),
                [0], [31], [30]*25, [5]*10, [7, 20]]
    else:
        if args.mode == "max":
            sizes = [25]*16
        elif args.mode == "mixed":
            sizes = [1, 7, 14, 15, 17, 19, 22, 25]
        else:
            sizes = [1, 25] + [rng.randint(1, 25) for _ in range(10)]
        msgs = [[rng.randrange(32) for _ in range(n)] for n in sizes]
    signal = capture(msgs, args.mode, args.seed)
    folder = Path(__file__).resolve().parent
    with (folder / "SIGNAL.txt").open("w") as f:
        print(0, 0, file=f)
        for t, width in signal:
            print(t, "10000", file=f)
            print(t + width, 0, file=f)
        print(t + width + 1, 0, file=f)
    (folder / "MSGS.json").write_text(json.dumps([{"msg": m, "bits": 5*len(m)} for m in msgs]))


if __name__ == "__main__":
    main()
