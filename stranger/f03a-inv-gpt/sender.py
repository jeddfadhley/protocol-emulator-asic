"""Generate a reproducible RUNTRIT capture for stranger/kit/run_receive.py."""
import argparse
import json
import os
import random

HERE = os.path.dirname(os.path.abspath(__file__))
WINDOWS = ((42, 58), (70, 90), (98, 122), (180, 220))
NOMINAL = (50, 80, 110, 200)


def crc8(data):
    crc = 0
    for d in data:
        crc ^= d
        for _ in range(8):
            crc = ((crc << 1) ^ (7 if crc & 128 else 0)) & 255
    return crc


def trits(data):
    bits = "".join(f"{d:08b}" for d in data + [crc8(data)])
    bits += "0" * (-len(bits) % 3)
    for i in range(0, len(bits), 3):
        yield from divmod(int(bits[i:i+3], 2), 3)


def widths(messages, mode, rng):
    if mode == "example":
        return [1, 200, 80, 110, 50, 80, 50, 110, 110, 80, 50, 80, 50, 50, 500]
    result = [1]
    for data in messages:
        for symbol in [3, *trits(data)]:
            lo, hi = WINDOWS[symbol]
            if mode == "min":
                n = lo
            elif mode == "max":
                n = hi
            elif mode == "windows":
                n = rng.randint(lo, hi)
            else:
                n = NOMINAL[symbol]
            result.append(n)
        result.append(400 if mode in ("min", "max") else rng.randint(500, 1500))
    if mode in ("fast", "slow", "jitter"):
        rate = {"fast": 0.97, "slow": 1.03, "jitter": rng.uniform(0.97, 1.03)}[mode]
        t = prev = 0
        for i, n in enumerate(result):
            t += n
            edge = round(t * rate) + rng.randint(-2, 2) + 10
            result[i] = edge - prev
            prev = edge
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["example", "min", "max", "windows",
                                         "fast", "slow", "jitter", "full"])
    parser.add_argument("--seed", type=int, default=403)
    args = parser.parse_args()
    rng = random.Random(args.seed)
    assert crc8([165]) == 0x72 and crc8([0x12, 0xab]) == 0x25
    if args.mode == "example":
        messages = [[165]]
    elif args.mode == "full":
        messages = [[rng.randrange(256) for _ in range(15)] for _ in range(16)]
    else:
        messages = [[165], [0x12, 0xab], [0], [255] * 15]
        for length in range(3, 15):
            messages.append([rng.randrange(256) for _ in range(length)])
        rng.shuffle(messages)
    with open(os.path.join(HERE, "messages.json"), "w") as out:
        json.dump([{"msg": m, "bits": 8 * len(m)} for m in messages], out)
    with open(os.path.join(HERE, "signal.txt"), "w") as out:
        clock = 0
        for i, n in enumerate(widths(messages, args.mode, rng)):
            print(clock, "10000" if i % 2 else "0", file=out)
            clock += n
        print(clock, "0", file=out)


if __name__ == "__main__":
    main()
