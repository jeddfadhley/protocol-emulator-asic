"""Write a runner signal and expected messages beside this script."""
import argparse
import json
from pathlib import Path
from random import Random

HERE = Path(__file__).resolve().parent


def masks(words):
    digits = [int(d) for w in words for d in f"{w:04o}"]
    c = 0
    for d in digits:
        c = (11 * c + d + 1) % 509
    digits.extend(map(int, f"{c:03o}"))
    levels = 0
    for d in digits:
        mask = (8, 1, 2, 11, 4, 13, 14, 7)[d]
        levels ^= mask
        yield mask
    yield levels


def signal(messages, rng, scale=1, start=10, tail=250, spacing=None,
           gap=None, spread=None, jitter=2):
    nominal = start
    flips = {}
    last = 0
    for i, words in enumerate(messages):
        for j, mask in enumerate(masks(words)):
            if j:
                nominal += spacing if spacing is not None else 50 * scale
            elif i:
                nominal += gap if gap is not None else rng.randint(300, 800) * scale
            wires = [1 << k for k in range(4) if mask >> k & 1]
            rng.shuffle(wires)
            times = []
            for k, bit in enumerate(wires):
                if spread is None:
                    offset = rng.randint(-jitter, jitter)
                else:
                    offset = (0, spread, rng.randint(0, spread))[k]
                t = round(nominal) + offset
                assert t >= 1
                times.append(t)
                flips[t] = flips.get(t, 0) ^ bit
            last = min(times)
    level = 0
    changes = [(0, 0)]
    for t in sorted(flips):
        level ^= flips[t]
        changes.append((t, level << 16))
    assert not level
    changes.append((last + tail, 0))
    return changes


def generate(mode, seed):
    rng = Random(seed)
    if mode == 'example':
        return [[1234, 7]], dict(start=1200, jitter=0)
    params = {
        'fast': dict(scale=.95, gap=285),
        'slow': dict(scale=1.05, gap=840),
        'tight': dict(start=1, spacing=42, gap=250, spread=12),
        'wide': dict(start=1, spacing=58, gap=250, spread=12),
        'random': dict(scale=rng.uniform(.95, 1.05)),
    }[mode]
    sizes = [10] * 16 if mode in ('fast', 'slow', 'tight', 'wide') else list(range(1, 11)) + [rng.randint(1, 10) for _ in range(6)]
    rng.shuffle(sizes)
    messages = [[rng.randrange(4096) for _ in range(n)] for n in sizes]
    messages[0] = [0] * sizes[0]
    messages[1] = [4095] * sizes[1]
    messages[2][0] = 0o1234
    return messages, params


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['example', 'fast', 'slow', 'random', 'tight', 'wide'])
    parser.add_argument('seed', type=int, nargs='?', default=1)
    args = parser.parse_args()
    msgs, params = generate(args.mode, args.seed)
    changes = signal(msgs, Random(args.seed + 1), **params)
    (HERE / 'SIGNAL.txt').write_text(''.join(f'{t} {v:x}\n' for t, v in changes))
    (HERE / 'MSGS.json').write_text(json.dumps([dict(msg=m, bits=12 * len(m)) for m in msgs]))
