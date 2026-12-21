"""Create inputs for stranger/kit/run_receive.py. Run with a mode argument."""
import argparse
import json
from math import ceil, floor
from pathlib import Path
import random

HERE = Path(__file__).resolve().parent
EXAMPLE = dict(a=83, b=2, s=1)


def edges(m):
    a, b, s = m['a'], m['b'], m['s']
    row_a = ([0] + [a >> i & 1 for i in range(6, 2, -1)]
             + [s] + [a >> i & 1 for i in range(2, -1, -1)])
    row_b = [0, b >> 2, b >> 1 & 1, s, b & 1]
    row_a.append(sum(row_a) % 2)
    row_b.append(sum(row_b) % 2)
    clocks = [(300*i, 1) for i in range(20)] + [(50+500*i, 2) for i in range(12)]
    sets = [(600*i-20, v) for i, v in enumerate(row_a) if i]
    sets += [(50+1000*i-20, v) for i, v in enumerate(row_b) if i not in (0, 3)]
    sets.append((5750, 0))
    d = 0
    for t, v in sorted(sets):
        if d != v:
            clocks.append((t, 4))
        d = v
    return sorted(clocks)


def generate(mode):
    rng = random.Random(1606)
    msgs = [EXAMPLE, dict(a=0, b=0, s=0), dict(a=127, b=7, s=1), dict(a=42, b=5, s=1)]
    msgs += [dict(a=rng.randrange(128), b=rng.randrange(8), s=rng.randrange(2))
             for _ in range(12)]
    rate = dict(fast=0.98, slow=1.02, random=1.00731).get(mode, 1)
    if mode == 'example':
        msgs = [EXAMPLE]
    if mode == 'dense':
        payloads = (dict(a=a, b=b, s=s) for a in range(128) for b in range(8) for s in (0, 1))
        msgs = [max(payloads, key=lambda m: len(edges(m)))] * 16
    changes = []
    origin = 0 if mode == 'fast' else 43
    for i, msg in enumerate(msgs):
        for j, (t, wire) in enumerate(edges(msg)):
            if mode in ('fast', 'slow', 'dense'):
                # Alternate the two furthest legal integers about t*f + 0.5.
                measured = floor(t*rate + 3) if (j+i) % 2 else ceil(t*rate - 2)
            elif mode == 'random':
                measured = round(t*rate + rng.uniform(-2, 2))
            else:
                measured = t
            if j == 0:
                offset = max(0, -measured)
            c = origin + measured + offset
            changes.append((c, wire))
            if t == 5700:
                last = c
        gap = ceil(2300*rate - 5)
        if mode == 'random':
            gap += rng.randrange(3000) + (65536 if i == 5 else 0)
        if mode == 'gaps':
            gap = (2998 + i) if i != 14 else 65537
        origin = last + gap
    return msgs, changes, origin


def write(msgs, changes, n):
    level = 0
    with (HERE / 'signal.txt').open('w') as out:
        if changes[0][0]:
            print('0 0', file=out)
        for c, mask in changes:
            level ^= mask
            print(c, f'{level << 16:x}', file=out)
        print(n, f'{level << 16:x}', file=out)
    (HERE / 'msgs.json').write_text(json.dumps([dict(msg=m, bits=11) for m in msgs]))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['example', 'fast', 'slow', 'random', 'dense', 'gaps'])
    write(*generate(parser.parse_args().mode))
