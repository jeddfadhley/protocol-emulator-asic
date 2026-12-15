"""Generate TALLY samples and expected messages for run_receive.py."""
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def bursts(message):
    c = 0x5a
    for b in message:
        c = (((c << 1) & 255) | (c >> 7)) ^ b
    bits = ''.join(f'{b:08b}' for b in message + [c])
    bits += '0' * (-len(bits) % 3)
    return [9] + [int(bits[i:i+3], 2) for i in range(0, len(bits), 3)] + [8]


def generate(groups, mode, rng):
    # Each edge is timed relative to the same origin, then jittered separately.
    scale = {'fast': .97, 'slow': 1.03, 'random': rng.uniform(.97, 1.03)}.get(mode, 1)
    jitter = mode in ('fast', 'slow', 'random')
    pulse, gap, boundary, setup = {
        'min': (40, 160, 600, 20),
        'max': (60, 240, 627, 220),
    }.get(mode, (50, 200, 1000, 100))
    changes = [(0, 0)]

    def edge(at, value):
        t = round(scale * at) + (rng.randint(-2, 2) if jitter else 0)
        assert t > changes[-1][0]
        changes.append((t, value))

    d = 0
    t = 0
    for i, group in enumerate(groups):
        t += boundary + (rng.randrange(1000) if jitter else 0) if i else 300
        for j, v in enumerate(group):
            if j:
                t += gap
            if d != v & 1:
                d = v & 1
                edge(t - setup, d << 1)
            for k in range(1 + (v >> 1)):
                if k:
                    t += pulse
                edge(t, (d << 1) | 1)
                t += pulse
                edge(t, d << 1)
    changes.append((changes[-1][0] + 1, 0))
    return changes


def save(changes, messages):
    with open(os.path.join(HERE, 'signal.txt'), 'w') as fh:
        for t, v in changes:
            print(t, f'{v << 16:x}', file=fh)
    with open(os.path.join(HERE, 'messages.json'), 'w') as fh:
        json.dump([dict(msg=m, bits=8 * len(m)) for m in messages], fh)


if __name__ == '__main__':
    mode = sys.argv[1]
    rng = random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 6)
    messages = [[12, 200]]
    if mode == 'full':
        messages = [[0] * 15, [255] * 15] + [
            [rng.randrange(256) for _ in range(15)] for _ in range(14)]
    elif mode != 'example':
        messages += [[rng.randrange(256) for _ in range(k)] for k in range(1, 16)]
    save(generate(list(map(bursts, messages)), mode, rng), messages)
