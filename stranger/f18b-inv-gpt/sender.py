"""Generate SIGNAL.txt and MSGS.json next to this script for run_receive.py."""
import json
from pathlib import Path
import random
import sys


def digits(values):
    # Independent big integer formulation of the check.
    text = ''.join(f'{v:04o}' for v in values)
    return text + f'{int(text, 8) % 61:02o}'


def pulses(text):
    return [1 << (i % 2) for i, d in enumerate(text) for _ in range(1 + int(d))]


def generate(case, seed=180):
    rng = random.Random(seed)
    runs = [(0, 1)]
    expected = []

    def send(values, *, text=None, fault=None, gap=1000, width=40, space=40,
             rate=None, good=True):
        train = pulses(digits(values) if text is None else text)
        message = []
        prev = 0
        for wire in train:
            for level, duration in ((wire, width), (0, space)):
                if rate is not None:
                    edge = round((len(message) + 1) * 40 * rate) + rng.randint(-2, 2)
                    duration, prev = edge - prev, edge
                if case == 'windows':
                    duration = rng.randint(28, 60)
                message.append((level, duration))
        message[-1] = (0, gap)
        if fault:
            fault(message)
        runs.extend(message)
        if good:
            expected.append(dict(msg=values, bits=12 * len(values)))

    if case == 'example':
        send([5, 300])
    elif case in ('cut', 'complete'):
        send([5, 300])
        send([0], gap=599 if case == 'cut' else 600, good=case == 'complete')
    elif case == 'wrap':
        send([0], gap=66000)
        send([1] * 10, gap=600)
    elif case == 'sweep':
        def sweep(runs):
            for j in range(0, len(runs) - 1, 2):
                step = (j // 2) % 33
                runs[j] = (runs[j][0], 28 + step)
                if j + 1 < len(runs) - 1:
                    runs[j + 1] = (0, 60 - step)
        for i in range(8):
            send([4095, 5, 300, i], fault=sweep, gap=600)
    elif case == 'short':
        for _ in range(16):
            send([0], width=28, space=28, gap=600)
    elif case == 'corners':
        for width, space in [(28, 28), (60, 60), (28, 60), (60, 28)]:
            for m in ([0], [4095], [0]*10, [5, 300, 61, 4095, 0]):
                send(m, width=width, space=space, gap=600)
    elif case in ('jitter', 'windows', 'max'):
        for i in range(16):
            m = [rng.randrange(4096) for _ in range(1 + i % 10)]
            if case == 'max':
                m = [4095] * 10
            send(m, rate=[0.95, 1.05, rng.uniform(.95, 1.05)][i % 3],
                 gap=rng.randint(600, 1500) if case == 'windows' else rng.randint(1000, 2000))
    elif case == 'errors':
        for text in ['000001', '000075', '000076', '000077', '00000',
                     '0000000', '00000000', '00', '0'*46, '800000']:
            send([0], text=text, good=False)
        for j in [0, 1, 4, 9, 10]:
            for length in [1, 27, 61, 599]:
                def damage(msg):
                    msg[j] = (msg[j][0], length)
                send([0], fault=damage, good=False)
            send([j])
        send([0], fault=lambda m: m.pop(1), good=False)
        send([0], fault=lambda m: m.insert(0, (2, 40)), good=False)
        send([0], fault=lambda m: m.__setitem__(2, (3, 40)), good=False)
        send([5, 300])
    else:
        raise ValueError(case)
    return runs, expected


def write(case, seed=180):
    runs, expected = generate(case, seed)
    root = Path(__file__).resolve().parent
    with (root / "SIGNAL.txt").open("w") as f:
        clock = 0
        for level, duration in runs:
            print(clock, f'{level << 16:06x}', file=f)
            clock += duration
        print(clock, '000000', file=f)
    (root / 'MSGS.json').write_text(json.dumps(expected) + '\n')


if __name__ == '__main__':
    write(sys.argv[1], *map(int, sys.argv[2:]))
