"""Build a TALLY signal and its expected payloads for run_receive.py."""
import json
import random
import sys
from pathlib import Path


def bursts(message):
    check = 0x5a
    for byte in message:
        check = ((check << 1) & 255 | (check >> 7)) ^ byte
    data = ''.join(f'{b:08b}' for b in message + [check])
    data += '0' * (-len(data) % 3)
    result = [(5, 1)]
    for i in range(0, len(data), 3):
        value = int(data[i:i+3], 2)
        result.append((1 + value // 2, value % 2))
    return result + [(5, 0)]


def signal(messages, mode, rng):
    return transmit([bursts(msg) for msg in messages], mode, rng)


def transmit(frames, mode, rng):
    changes = [(0, 0)]
    fall = 0
    d = 0
    for frame in frames:
        rate = {'fast': .97, 'slow': 1.03, 'random': rng.uniform(.97, 1.03)}.get(mode, 1)
        high, short, long, gap = {
            'min': (40, 40, 160, 600),
            'max': (60, 60, 240, 1000)
        }.get(mode, (50, 50, 200, rng.randint(1000, 3000)))
        def edge(t):
            jitter = rng.randint(-2, 2) if mode in ('fast', 'slow', 'random') else 0
            return round(t) + jitter
        for i, (n, level) in enumerate(frame):
            if mode == 'windows':
                long = rng.randint(160, 240)
                gap = rng.randint(600, 5000)
            rise = fall + rate * (long if i else gap)
            if d != level:
                d = level
                t = {'min': rise-20, 'max': fall+20}.get(mode, rise-100*rate)
                if mode == 'windows':
                    t = rng.randint(round(fall)+20, round(rise)-20)
                changes.append((edge(t), 2*d))
            for _ in range(n):
                if mode == 'windows':
                    high = rng.randint(40, 60)
                    short = rng.randint(40, 60)
                fall = rise + rate * high
                changes.append((edge(rise), 2*d+1))
                changes.append((edge(fall), 2*d))
                rise = fall + rate * short
    changes.append((round(fall)+1000, 0))
    return changes


def write(messages, changes):
    folder = Path(__file__).parent
    with (folder/'signal.txt').open('w') as f:
        for t, value in changes:
            print(t, f'{value << 16:x}', file=f)
    items = [dict(msg=m, bits=8*len(m)) for m in messages]
    (folder/'msgs.json').write_text(json.dumps(items))


if __name__ == '__main__':
    mode = sys.argv[1]
    rng = random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 1)
    messages = [[12, 200]]
    if mode != 'example':
        messages += [[rng.randrange(256) for _ in range(n)] for n in range(1, 16)]
        messages[-1] = [0 if mode == 'min' else 255] * 15
    if mode == 'dense':
        messages = [[0] * 15 for _ in range(16)]
        mode = 'min'
    write(messages, signal(messages, mode, rng))
