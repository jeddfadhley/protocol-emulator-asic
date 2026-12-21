"""Write SIGNAL.txt and MSGS.json alongside this script for run_receive.py."""
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
WINDOWS = [(43, 57), (91, 109), (139, 161), (187, 213)]


def check(msg):
    c = 0
    for b in msg:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ (0x2f if c & 128 else 0)) & 255
    return c


def frame(msg, corrupt=False):
    units = [4, 4]
    for byte in msg + [check(msg) ^ int(corrupt)]:
        for shift in (6, 4, 2, 0):
            symbol = (byte >> shift) & 3
            units.append(symbol + 1)
            if symbol == 3:
                units.append(1)
    units.extend([4, 4])
    if len(units) % 2 == 0:
        units.append(1)
    return units


def generate(messages, mode, seed=123, gap=None, corrupt=False):
    rng = random.Random(seed)
    clock = 0
    changes = ['0 0']
    counts = [0]*4
    for msg in messages:
        clock += gap if gap is not None else rng.randint(1000, 4000)
        rate = {'fast': 48.5, 'slow': 51.5}.get(mode, rng.uniform(48.5, 51.5))
        ideal = 0
        prev = 0
        for i, u in enumerate(frame(msg, corrupt)):
            changes.append(f'{clock} {0 if i % 2 else 0x10000:x}')
            lo, hi = WINDOWS[u-1]
            ideal += u * rate
            edge = round(ideal) + rng.randint(-2, 2)
            n = {'min': lo, 'max': hi, 'nominal': 50*u,
                 'windows': rng.randint(lo, hi)}.get(mode, edge-prev)
            if mode == 'sweep':
                n = lo + counts[u-1] % (hi - lo + 1)
                counts[u-1] += 1
            prev = edge
            assert lo <= n <= hi
            clock += n
        changes.append(f'{clock} 0')
    if mode == 'sweep':
        assert all(k >= hi - lo + 1 for k, (lo, hi) in zip(counts, WINDOWS))
    changes.append(f'{clock + 1500} 0')
    (HERE / 'SIGNAL.txt').write_text('\n'.join(changes) + '\n')
    (HERE / 'MSGS.json').write_text(json.dumps(
        [dict(msg=m, bits=8*len(m)) for m in messages]) + '\n')


if __name__ == '__main__':
    assert check([242]) == 0x86 and check([1, 2, 3]) == 0x82
    mode = sys.argv[1] if len(sys.argv) > 1 else 'nominal'
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 123
    rng = random.Random(seed)
    if mode == 'nominal':
        generate([[242], [1, 2, 3]], mode, gap=1500)
    elif mode == 'burst':
        generate([[0]*16 for _ in range(12)], 'min', gap=600)
    elif mode in ('bytes', 'sweep'):
        generate([list(range(i, i + 16)) for i in range(0, 256, 16)],
                 'min' if mode == 'bytes' else 'sweep', gap=600)
    elif mode == 'stuff':
        generate([[255]*16 for _ in range(8)], 'max', gap=1000)
    elif mode == 'short':
        generate([[0] for _ in range(16)], 'min', gap=600)
    elif mode == 'crc':
        generate([[242]], 'nominal', corrupt=True)
    else:
        messages = [[rng.randrange(256) for _ in range(n)] for n in range(1, 17)]
        messages[5] = [0xff]*6
        messages[14] = [0]*15
        generate(messages, mode, seed, gap=600 if mode == 'min' else None)
