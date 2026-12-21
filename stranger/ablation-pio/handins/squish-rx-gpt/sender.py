"""Generate SIGNAL.txt and MSGS.json for the programmer's runner."""

import argparse
import json
import os
import random


HERE = os.path.dirname(os.path.abspath(__file__))


def lengths(data):
    n = 12
    yield n
    for byte in data:
        for shift in reversed(range(8)):
            n += 1 if byte & (1 << shift) else -1
            yield n
            if n in (8, 16):
                n = 12
                yield n


def write(messages, jitter, gap, initial):
    t = 0
    v = initial << 16
    with open(os.path.join(HERE, "SIGNAL.txt"), "w") as f:
        print(t, format(v, "x"), file=f)
        t = 1
        for msg in messages:
            for n in lengths(msg):
                v ^= 1 << 16
                print(t, format(v, "x"), file=f)
                t += 5 * n + jitter()
            v ^= 1 << 16
            print(t, format(v, "x"), file=f)
            t += gap()
        print(t, format(v, "x"), file=f)
    with open(os.path.join(HERE, "MSGS.json"), "w") as f:
        json.dump([dict(msg=m, bits=len(m)*8) for m in messages], f)


def generate(case, seed):
    rng = random.Random(seed)
    initial = seed % 2
    examples = [[240], [180], [176, 0, 255], [7], [0]*16, [255]*16,
                [0x55]*16, [0xaa]*16, [0x15]+[0x55]*15, [0xea]+[0xaa]*15]
    if case == "still":
        write([], None, None, 1)
    elif case == "examples":
        write(examples, lambda: rng.randint(-1, 1), lambda: 250, initial)
    elif case == "short":
        write([[0x15]] * 16, lambda: -1, lambda: 250, initial)
    elif case == "dense":
        write([[0x15] + [0x55]*15] * 16, lambda: -1, lambda: 250, initial)
    elif case == "long":
        messages = [[0x15] + [0x55]*15 if i in (1, 8, 14) else [0xf0] for i in range(16)]
        write(messages, lambda: -1, lambda: 10000, initial)
    elif case == "random":
        messages = [[rng.randrange(256) for _ in range(n)] for n in range(1, 17)]
        rng.shuffle(messages)
        write(messages, lambda: rng.randint(-1, 1), lambda: rng.randint(250, 5000), initial)
    else:
        messages = [list(range(i, i+16)) for i in range(0, 256, 16)]
        write(messages, lambda: int(case), lambda: 250, initial)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", nargs="?", default="examples",
                        choices=["examples", "short", "dense", "long", "random", "still", "-1", "0", "1"])
    parser.add_argument("seed", type=int, nargs="?", default=1234)
    args = parser.parse_args()
    generate(args.case, args.seed)
