"""Generate local run_receive.py inputs from TASK.md, in this directory."""
import json
import random
from pathlib import Path
from functools import reduce
from operator import xor


def size(h):
    if h < 32:
        return 1
    if h < 128:
        return 2 + (h - 32) // 16
    if h < 224:
        return 8 + (h - 128) // 8
    return 20 + (h - 224) // 4


def packet_bits(message, preamble):
    yield from [1] * preamble
    for byte in message + [reduce(xor, message)]:
        yield 0
        yield from ((byte >> i) & 1 for i in range(8))
        yield 1 ^ (bin(byte).count("1") & 1)
        yield 1


def signal(cases, rng):
    # One unit of time is a core clock. Apply jitter to absolute
    # transition times, without accumulating it in the cell period.
    edges = [(0, 0)]
    for message, period, preamble, gap, jitter in cases:
        assert len(message) == 1 + size(message[0])
        offsets = []
        for i, bit in enumerate(packet_bits(message, preamble)):
            offsets.append(2 * i)
            if bit:
                offsets.append(2 * i + 1)
        offsets.append(2 * i + 2)
        if len(offsets) % 2:
            offsets.append(2 * i + 3)
        if jitter == 'random':
            errors = [rng.randint(-250, 250) for _ in offsets]
        else:
            errors = [jitter * (-1)**k for k in range(len(offsets))]
        base = edges[-1][0] + gap - errors[0]
        for offset, error in zip(offsets, errors):
            t = base + round(offset * period / 2) + error
            edges.append((t, edges[-1][1] ^ 0x10000))
        assert edges[-1][1] == 0
    edges.append((edges[-1][0] + 100000, 0))
    return edges


def suite():
    rng = random.Random(20261215)
    fast = ([0, 255], 24040, 11, 100000, 250)
    slow = ([32, 0x55, 0xaa], 26040, 25, 400000, -250)
    mixed = [fast, slow, ([81, 5, 0, 128, 255, 7], 25000, 17, 100001, 0)]
    for h in [31, 1, 33, 2, 16, 47, 3]:
        msg = [h] + [rng.randrange(256) for _ in range(size(h))]
        mixed.append((msg, rng.uniform(24040, 26040), rng.randint(11, 25),
                      rng.randint(100000, 400000), 'random'))
    return {'fast': [fast], 'slow': [slow], 'mixed': mixed}


if __name__ == '__main__':
    folder = Path(__file__).resolve().parent
    for name, cases in suite().items():
        edges = signal(cases, random.Random(791))
        print(name, edges[-1][0], 'clocks')
        (folder / (name + '.txt')).write_text(''.join(
            f'{clock} {pins:x}\n' for clock, pins in edges))
        (folder / (name + '.json')).write_text(json.dumps([
            dict(msg=m, bits=8 * len(m)) for m, *_ in cases]))
