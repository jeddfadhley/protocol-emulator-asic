"""Generate Change Portrait inputs for stranger/kit/run_receive.py."""
import argparse
from fractions import Fraction
import json
import random


def encode(a, b):
    common, either = a & b, a | b
    bits = f"{common:04b}{either:04b}"
    bits += "".join(str((a >> i) & 1) for i in (3, 2, 1, 0) if (a ^ b) & (1 << i))
    bits += str(bits.count("1") % 2)
    return "1110" + "".join("01" if bit == "1" else "10" for bit in bits) + "01"


def edges(halves, rate, jitter, rng):
    # An edge can land at any integer in the +/-2 interval around
    # its ideal instant, including a jittered origin and final fall.
    phase = Fraction(rng.randrange(10), 10) if jitter == "random" else 0
    positions = []
    for i, level in enumerate(halves + "0"):
        if level == ("0" if not i else halves[i - 1]):
            continue
        ideal = i * 100 * rate + phase
        lo, hi = -((-ideal) // 1) - 2, ideal // 1 + 2
        if jitter == "random":
            t = rng.randint(lo, hi)
        elif jitter == "none":
            t = round(ideal)
        else:
            t = (lo, hi)[(len(positions) + int(jitter == "minus")) % 2]
        positions.append(t)
    return [t - positions[0] for t in positions]


def generate(pairs, rate, jitter, rng, extra=0):
    changes = [(0, 0)]
    start = 1
    for a, b in pairs:
        times = edges(encode(a, b), rate, jitter, rng)
        changes.extend((start + t, (1 - i % 2) << 16) for i, t in enumerate(times))
        gap = -((-2000 * rate) // 1) - 4 + rng.randint(0, extra)
        start += times[-1] + gap
    return changes + [(start, 0)]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("prefix")
    ap.add_argument("--rate", type=Fraction, default=Fraction(1))
    ap.add_argument("--jitter", choices=["none", "plus", "minus", "random"], default="none")
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--extra", type=int, default=0, help="maximum additional idle ticks")
    ap.add_argument("--count", type=int, default=16)
    ap.add_argument("--block", type=int, help="16 ordered pairs starting at 16*block")
    args = ap.parse_args()
    rng = random.Random(args.seed)
    if args.block is None:
        pairs = [(10, 6)] + [(rng.randrange(16), rng.randrange(16)) for _ in range(args.count - 1)]
    else:
        pairs = [(args.block, b) for b in range(16)]
    changes = generate(pairs, args.rate, args.jitter, rng, args.extra)
    with open(args.prefix + ".txt", "w") as f:
        for t, v in changes:
            print(t, f"{v:x}", file=f)
    with open(args.prefix + ".json", "w") as f:
        json.dump([{"msg": {"earlier": a, "later": b}, "bits": 8} for a, b in pairs], f)


if __name__ == "__main__":
    main()
