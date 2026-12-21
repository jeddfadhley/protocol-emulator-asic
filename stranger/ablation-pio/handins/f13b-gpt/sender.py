"""Create inputs for run_receive.py. Run from the repository root."""
import argparse
import json
import os
import random


def encode(n):
    a, b, c, d = (n >> k & 1 for k in (3, 2, 1, 0))
    return [a, b, c, d, a ^ b ^ c, a ^ b ^ d, a ^ c ^ d, b ^ c ^ d]


def frame(msg, flips):
    words = [encode(len(msg)-1)] + [encode(n) for byte in msg
                                    for n in (byte >> 4, byte & 15)]
    for w in words:
        for j in next(flips):
            w[j] ^= 1
    return words[0] + [b for row in zip(*words[1:]) for b in row]


def corrupt(mode, rng):
    i = 0
    while True:
        if mode == "cycle":
            yield [i % 8]
        elif mode == "random":
            yield rng.sample(range(8), rng.randrange(2))
        elif mode == "double" and i == 1:
            yield [0, 5]
        else:
            yield []
        i += 1


def generate(msgs, mode, damage, rng):
    flips = corrupt(damage, rng)
    rate = {"fast": 0.97, "slow": 1.03, "random": rng.uniform(.97, 1.03)}.get(mode, 1)
    fixed = {"min": 38, "max": 62, "nominal": 50}.get(mode)
    def jitter():
        return rng.randint(-2, 2) if not fixed else 0

    events = []
    start = 50
    for msg in msgs:
        bits = frame(msg, flips)
        for j, bit in enumerate(bits):
            if fixed:
                edge = start + fixed * j
                offset = (11 if j % 2 else fixed-11) if mode != "nominal" else 25
                data = edge - offset
            else:
                edge = start + round(j * 50 * rate) + jitter()
                data = start + round((j * 50 - 25) * rate) + jitter()
            events.append((data, 1, bit))
            events.append((edge, 0, 1 - j % 2))
        if fixed:
            events.append((edge + (25 if mode == "nominal" else 11), 1, 0))
            start = edge + (500 if mode == "nominal" else 150)
        else:
            events.append((start + round((50*j+25)*rate) + jitter(), 1, 0))
            start += round((50*j+rng.randint(300, 1100))*rate)
    level = 0
    yield 0, 0
    for t, pin, bit in sorted(events):
        if level >> pin & 1 != bit:
            level ^= 1 << pin
            yield t, level << 16
    yield edge + 150, 0


def main():
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["min", "max", "nominal", "fast", "slow", "random"])
    p.add_argument("--damage", choices=["clean", "cycle", "random", "double"], default="clean")
    p.add_argument("--seed", type=int, default=13)
    p.add_argument("--sizes", type=int, nargs="+")
    p.add_argument("--example", action="store_true")
    p.add_argument("--prefix", default="test")
    args = p.parse_args()
    rng = random.Random(args.seed)
    msgs = [[92]] if args.example else [
        [rng.randrange(256) for _ in range(n)] for n in args.sizes or range(1, 17)]
    prefix = os.path.join(os.path.dirname(__file__), args.prefix)
    with open(prefix + ".txt", "w") as signal:
        for t, v in generate(msgs, args.mode, args.damage, rng):
            print(t, format(v, "x"), file=signal)
    with open(prefix + ".json", "w") as expected:
        json.dump([{"msg": m, "bits": 8*len(m)} for m in msgs], expected)


if __name__ == "__main__":
    main()
