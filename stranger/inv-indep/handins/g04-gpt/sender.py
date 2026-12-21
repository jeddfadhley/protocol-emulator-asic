"""Generate SIGNAL.txt and MSGS.json beside this file for run_receive.py."""

import argparse
import itertools
import json
import random
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXAMPLE = [[2, 17], [0, 5], [3, 63], [1, 32]]


def encode(msg):
    header = msg[0][0]
    records = [0] * 4
    for i, (station, reading) in enumerate(msg):
        header ^= reading << 2
        records[station] = (reading << 2) | msg[(i + 1) % 4][0]
    return [header] + records


def edges(chars, bad_stop=False):
    prev = 1
    for j, value in enumerate(chars):
        cells = [0] + [(value >> k) & 1 for k in range(8)] + [1]
        if bad_stop and j == 0:
            cells[9] = 0
        for k, bit in enumerate(cells):
            if bit != prev:
                yield j * 10 + k, bit
            prev = bit


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--seed", type=int, default=4)
    ap.add_argument("--scale", type=Fraction, default=Fraction(1))
    ap.add_argument("--lead", type=int, default=5)
    ap.add_argument("--gap", type=int, default=0, help="max extra idle ticks")
    ap.add_argument("--jitter", choices=("none", "random", "alternate"), default="none")
    ap.add_argument("--damage", choices=("xor", "cycle", "closure", "early", "glitch",
                                         "tail", "stop", "partial", "gap", "rate"))
    args = ap.parse_args()
    if args.damage and args.count < 1:
        ap.error("damage needs a message")
    if args.damage in ("gap", "rate") and args.count < 2:
        ap.error("gap and rate damage need at least two messages")
    if args.damage == "gap" and args.gap:
        ap.error("use minimum spacing to test a short gap")
    if args.jitter != "none" and args.lead < 2:
        ap.error("allow at least two lead ticks for negative jitter")
    rng = random.Random(args.seed)
    perms = list(itertools.permutations(range(4)))
    rng.shuffle(perms)
    lines = [(0, 1)]
    items = []
    b = Fraction(args.lead)
    for n in range(args.count):
        readings = {1: [0]*4, 2: [63]*4, 3: [21]*4, 4: [42]*4}.get(n)
        msg = [[i, readings[j] if readings else rng.randrange(64)]
               for j, i in enumerate(perms[n % 24])]
        if n == 0:
            msg = EXAMPLE
        items.append({"msg": msg, "bits": 32})
        chars = encode(msg)
        damage = args.damage if n == args.count - 1 else None
        if damage == "xor":
            chars[0] ^= 4
        if damage in ("cycle", "closure"):
            owner = msg[0 if damage == "cycle" else 3][0]
            chars[1 + owner] = (chars[1 + owner] & ~3) | owner
        if damage == "partial":
            chars.pop()
        if damage == "gap":
            b -= 10
        cell = 200 * args.scale + (1 if damage == "rate" else 0)
        for j, (i, bit) in enumerate(edges(chars, damage == "stop")):
            t = b + i * cell
            lo, hi = -((-t) // 1) - 2, t // 1 + 2
            tick = {"none": round(t), "random": rng.randint(lo, hi),
                    "alternate": hi if j % 2 else lo}[args.jitter]
            if damage == "early" and j == 1:
                tick -= 10
            if tick == 0:
                lines.clear()
            lines.append((tick, bit))
            if damage == "glitch" and j == 0:
                lines.extend([(tick + 1, 1), (tick + 2, 0)])
        b += cell * 60
        if n + 1 < args.count:
            b += rng.randint(0, args.gap)
    lines.append((int(-(-b // 1)) - (10 if args.damage == "tail" else 0), 1))
    (HERE / "SIGNAL.txt").write_text("".join(f"{t} {bit << 16:x}\n" for t, bit in lines))
    (HERE / "MSGS.json").write_text(json.dumps([] if args.damage else items) + "\n")


if __name__ == "__main__":
    main()
