"""Generate RAILFLIP-T2 test captures locally, without a decoder."""
import argparse
import json
import os
import random

HERE = os.path.dirname(os.path.abspath(__file__))


def bits(n, width):
    return [int(b) for b in format(n, f"0{width}b")]


def frame(msg):
    data = bits(msg["ch"], 3) + bits(len(msg["words"]), 3)
    for w in msg["words"]:
        data.extend(bits(w, 16))
    r = 255
    for i, b in enumerate(data):
        f = b ^ (r >> 7)
        r = r * 2 % 256
        if f:
            r ^= 0x31 if i % 2 else 7
    data.extend(bits(r, 8))
    return data + [1 - data.count(0) % 2, 1]


def messages(mode, rng):
    if mode == "example":
        return [dict(ch=5, words=[]), dict(ch=5, words=[1])]
    result = []
    for i in range(16):
        k = {"empty": 0, "full": 7}.get(mode, i % 8)
        values = [0, 65535, 0x8000, 0xaaaa, 0x5555, 1, 0xff]
        words = values[:k] if i < 8 else [rng.randrange(65536) for _ in range(k)]
        result.append(dict(ch=(i if i < 8 else rng.randrange(8)), words=words))
    return result


def capture(msgs, mode, rng):
    scale = {"fast": 0.97, "slow": 1.03, "random": rng.uniform(.97, 1.03)}.get(mode, 1)
    t = 0
    events = []
    for i, msg in enumerate(msgs):
        for j, bit in enumerate(frame(msg)):
            if mode in ("min", "max", "sweep"):
                dt = {"min": 40, "max": 60, "sweep": 40 + len(events) % 21}[mode]
                t += dt if j else 500
                offset = 0
            elif mode in ("fast", "slow", "random"):
                gap = rng.randrange(1000, 2200) if mode == "random" else 1000
                t += scale * (50 if j else gap)
                offset = rng.randint(-2, 2) if mode == "random" else 2 * (-1)**j
            else:
                t += 50 if j else 1000
                offset = 0
            events.append((round(t) + offset, 1 << bit))
    return events


def changes(events, tail=500):
    v = 0
    yield 0, v
    for t, mask in events:
        v ^= mask << 16
        yield t, v
    yield events[-1][0] + tail, v


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["nominal", "min", "max", "sweep", "fast", "slow", "random"])
    parser.add_argument("data", choices=["example", "mixed", "empty", "full"])
    parser.add_argument("--seed", type=int, default=505)
    args = parser.parse_args()
    rng = random.Random(args.seed)
    msgs = messages(args.data, rng)
    assert frame(dict(ch=5, words=[])) == bits(0xa053, 16)
    assert frame(dict(ch=5, words=[1]))[-10:-2] == bits(0xeb, 8)
    with open(os.path.join(HERE, "SIGNAL.txt"), "w") as f:
        for t, v in changes(capture(msgs, args.mode, rng)):
            print(t, f"{v:06x}", file=f)
    with open(os.path.join(HERE, "MSGS.json"), "w") as f:
        json.dump([dict(msg=m, bits=6 + 16 * len(m["words"])) for m in msgs], f)
