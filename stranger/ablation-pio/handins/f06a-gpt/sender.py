"""Write a TALLY stimulus and its expected messages for run_receive.py."""
import argparse
import json
from pathlib import Path
import random


def symbols(msg):
    c = 0x5a
    for b in msg:
        c = ((c << 1) & 255 | c >> 7) ^ b
    bits = ''.join(f'{b:08b}' for b in msg + [c])
    bits += '0' * (-len(bits) % 3)
    return [int(bits[i:i+3], 2) for i in range(0, len(bits), 3)]


def generate(frames, mode, rng, gap=1000, burst_gap=200):
    timing = {'min': (40, 40, 160, 600), 'max': (60, 60, 240, 1000)}
    rate = {'fast': .97, 'slow': 1.03, 'random': rng.uniform(.97, 1.03)}.get(mode, 1)
    jitter = mode in ('fast', 'slow', 'random')
    changes = [(0, 0)]
    t = 0
    dat = 0

    def edge(value):
        changes.append((round(t * rate) + (rng.randint(-2, 2) if jitter else 0), value))

    for frame in frames:
        for i, v in enumerate(frame):
            if mode == 'windows':
                delta = rng.choice((160, 240)) if i else rng.choice((600, 1000))
            elif mode in timing:
                delta = timing[mode][2 if i else 3]
            else:
                delta = burst_gap if i else gap + (rng.randrange(3001) if jitter else 0)
            if v & 1 != dat:
                dat = v & 1
                lead = rng.choice((20, delta - 20)) if mode == 'windows' else 100
                t += delta - lead
                edge(dat << 1)
                t += lead
            else:
                t += delta
            for j in range((v >> 1) + 1):
                high, low = timing.get(mode, (50, 50))[:2]
                if mode == 'windows':
                    high, low = rng.choice((40, 60)), rng.choice((40, 60))
                if j:
                    t += low
                edge(1 | dat << 1)
                t += high
                edge(dat << 1)
    if dat:
        t += 100
        edge(0)
    return changes + [(changes[-1][0] + 1, 0)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('mode', choices=['example', 'fast', 'slow', 'random', 'min', 'max', 'windows'])
    ap.add_argument('--seed', type=int, default=42)
    ap.add_argument('--gap', type=int, default=1000)
    ap.add_argument('--fill', type=int)
    ap.add_argument('--fault', choices=['check', 'pad', 'count', 'cut', 'start',
                                       'end', 'short', 'long', 'early', 'late', 'boundary'])
    args = ap.parse_args()
    rng = random.Random(args.seed)
    assert symbols([12, 200]) == [0, 3, 1, 4, 4, 2, 7, 1]
    if args.fault:
        messages = [[12], [12, 200]]
    elif args.mode == 'example':
        messages = [[12, 200]]
    elif args.fill is not None:
        messages = [[args.fill] * 15 for _ in range(8)]
    else:
        messages = [[rng.randrange(256) for _ in range(n)] for n in range(1, 16)]
        rng.shuffle(messages)
    frames = [[9] + symbols(m) + [8] for m in messages]
    # Negative tests leave the original payloads in msgs.json. Look for
    # "returned: []" and rule compliance, not a match to those payloads.
    burst_gap = 200
    if args.fault == 'check':
        frames[1][-2] ^= 1
    elif args.fault == 'pad':
        frames[0][-2] |= 1
    elif args.fault == 'count':
        frames[1].insert(-1, 0)
    elif args.fault == 'cut':
        frames[1].pop()
    elif args.fault == 'start':
        frames[1][0] = 8
    elif args.fault == 'end':
        frames[0][-1] = 9
    elif args.fault in ('short', 'long'):
        frames[1] = [9] + symbols([] if args.fault == 'short' else [1]*16) + [8]
    elif args.fault in ('early', 'late'):
        burst_gap = 159 if args.fault == 'early' else 241
    elif args.fault == 'boundary':
        args.gap = 599
    changes = generate(frames, args.mode, rng, args.gap, burst_gap)
    directory = Path(__file__).parent
    (directory / 'signal.txt').write_text(''.join(f'{t} {v<<16:x}\n' for t, v in changes))
    (directory / 'msgs.json').write_text(json.dumps([dict(msg=m, bits=8*len(m)) for m in messages]))


if __name__ == '__main__':
    main()
