"""Write a runner stimulus and its expected messages next to this file."""
from pathlib import Path
import json
import random
import sys

HERE = Path(__file__).resolve().parent


def crc(values):
    c = 255
    for v in values:
        c ^= v
        for _ in range(8):
            c = ((c << 1) ^ (29 if c & 128 else 0)) & 255
    return c


def bursts(tag, data, flip=0):
    ds = [tag >> 2, tag & 3]
    for v in data + [crc([tag] + data) ^ flip]:
        ds.extend((v >> i) & 3 for i in [6, 4, 2, 0])
    counts = [d+1 for d in ds]
    return counts + [6-sum(counts[i::2])%2 for i in range(2)]


def generate(mode, seed):
    rng = random.Random(seed)
    assert crc([9]) == 0x31 and crc([49, 50, 51]) == 0x9d
    assert bursts(9, []) == [3, 2, 1, 4, 1, 2, 5, 6]
    messages = [(9, [])] + [(n, [rng.randrange(256) for _ in range(n)]) for n in range(15)]
    if mode == 'example':
        messages = messages[:1]
    if mode in ('fast', 'slow', 'mixed'):
        messages = [(i, [255 if i%2 else 0]*14) for i in range(16)]
    if mode == 'max':
        messages = [(15, [255]*14)]*8
    if mode == 'zeros':
        messages = [(i, [0]*14) for i in range(16)]
    if mode == 'escape':
        messages = [(i, [0, 255, 251+i%5]+[0]*11) for i in range(16)]
    if mode == 'special':
        messages = [(9, [255, 0, 0, 255, 255])]
        for n in (1, 2, 13, 14):
            prefix = [0]*(n-1)
            for c in (0, 255):
                b = next(b for b in range(256) if crc([n]+prefix+[b]) == c)
                messages.append((n, prefix+[b]))
    signal = ['0 0']
    expected = []
    t = 0
    levels = 0
    rate = {'early': .97, 'late': 1.03}.get(mode, rng.uniform(.97, 1.03))
    for tag, data in messages:
        counts = bursts(tag, data)
        first = True
        for i, count in enumerate(counts):
            for _ in range(count):
                levels ^= 1 << (i%2)
                if mode in ('fast', 'zeros', 'escape', 'special'):
                    t += 500 if first else 30
                elif mode in ('slow', 'max'):
                    t += 2500 if first else 150
                elif mode in ('mixed', 'range'):
                    t += rng.randint(500, 2500) if first else rng.choice([30, 150, rng.randint(30, 150)])
                elif mode == 'example':
                    t += 1 if first else 50
                else:
                    t += (rng.randint(1000, 2500) if first else 50)*rate
                jitter = rng.randint(-2, 2) if mode in ('early', 'late', 'random') else 0
                edge = round(t) + jitter
                signal.append(f'{edge} {levels<<16:x}')
                first = False
        assert not levels
        expected.append(dict(msg=dict(tag=tag, data=data), bits=4+8*len(data)))
    signal.append(f'{edge+1} 0')
    (HERE/'signal.txt').write_text('\n'.join(signal)+'\n')
    (HERE/'messages.json').write_text(json.dumps(expected)+'\n')


if __name__ == '__main__':
    generate(sys.argv[1], int(sys.argv[2]) if len(sys.argv)>2 else 191)
