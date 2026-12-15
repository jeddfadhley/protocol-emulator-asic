"""Generate STAIRCASE-RUNS test captures for stranger/kit/run_receive.py."""

import argparse
import json
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent


def crc(data):
    c = 0
    for b in data:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ (7 if c & 128 else 0)) & 255
    return c


def runs(msg, corrupt=False):
    data = [len(msg) - 1] + msg
    digits = []
    for b in data + [crc(data) ^ int(corrupt)]:
        digits.extend((b >> shift) & 3 for shift in (6, 4, 2, 0))
    return [8, 4, 2, 2] + [2 + d for d in digits[2:]] + [6]


def frame(msg, unit, jitter):
    offsets = [0]
    for k in runs(msg):
        offsets.append(offsets[-1] + k)
    edges = [round(t * unit) + jitter(i) for i, t in enumerate(offsets)]
    return [b - a for a, b in zip(edges, edges[1:])]


def write_capture(frames, gaps, prefix='signal', lead=1, tail=1):
    time = lead
    changes = [(0, 0)]
    items = []
    for i, (msg, widths) in enumerate(frames):
        if i:
            time += gaps[i-1]
        items.append(dict(msg=msg, bits=8 * len(msg)))
        changes.append((time, 1))
        for j, n in enumerate(widths):
            time += n
            changes.append((time, j % 2))
    changes.append((time + tail, changes[-1][1]))
    (HERE / (prefix + '.txt')).write_text(''.join(
        f'{t} {level << 16:x}\n' for t, level in changes))
    (HERE / (prefix + '.json')).write_text(json.dumps(items) + '\n')


def generate(case, seed):
    rng = random.Random(seed)
    assert crc(b'123456789') == 0xf4 and crc([1, 18, 197]) == 0x43
    if case == 'example':
        return [([18, 197], [80*k for k in runs([18, 197])])], []
    frames = []
    gaps = []
    scale = rng.uniform(.97, 1.03)
    for i in range(16):
        msg = [rng.randrange(256) for _ in range(i+1)]
        unit = scale * rng.randint(40, 160)
        jitter = lambda j: rng.randint(-2, 2)
        gap = rng.randint(1000, 5000)
        if case in ('fast', 'slow'):
            unit = 38.8 if case == 'fast' else 164.8
            gap = 1000
            if i % 2:
                jitter = lambda j: 2 if j % 2 else -2
            if i in (0, 14, 15):
                msg = [0 if i != 14 else 255] * (i + 1)
        if case == 'capacity':
            msg = list(range(16*i, 16*i+16))
            gap = 1000
            unit = 38.8
        frames.append((msg, frame(msg, unit, jitter)))
        gaps.append(gap)
    return frames, gaps


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case', choices=['example', 'fast', 'slow', 'mixed', 'capacity'])
    parser.add_argument('--seed', type=int, default=113)
    args = parser.parse_args()
    write_capture(*generate(args.case, args.seed))
