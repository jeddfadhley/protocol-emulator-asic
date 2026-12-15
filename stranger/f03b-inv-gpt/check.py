"""Run from the repository root with python3 -B stranger/f03b/check.py."""
import json
from pathlib import Path
import random
import subprocess
import sys
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
WINDOWS = [(33, 47), (72, 88), (111, 129), (150, 170)]


def digits(ch, vals):
    data = [ch >> 2, ch & 3]
    for val in vals:
        data.extend((val >> shift) & 3 for shift in range(10, -1, -2))
    check = sum((2 * i + 1) * s for i, s in enumerate(data)) % 16
    return data + list(divmod(check, 4))


def frame(data, mode, rng):
    """Alternating low and high runs, starting at START, ending in GAP."""
    if mode in ('min', 'max', 'tight'):
        # Stress the receiver windows even beyond sender clock tolerances.
        upper = int(mode != 'min')
        period = 214 if mode == 'max' else 186
        runs = [428, 112] if upper else [372, 88]
        for d in data:
            low = WINDOWS[d][upper]
            runs.extend([low, period - low])
        runs[-1] = 600
        return runs

    rate = {'fast': 0.97, 'slow': 1.03, 'nominal': 1.0}.get(mode, rng.uniform(.97, 1.03))
    nominal = [400, 100]
    for d in data:
        low = 40 * (d + 1)
        nominal.extend([low, 200 - low])
    nominal[-1] = rng.randint(800, 1600)
    t = 0
    edges = [0]
    for run in nominal:
        t += run
        jitter = 0 if mode == 'nominal' else rng.randint(-2, 2)
        edges.append(round(rate * t) + jitter)
    return [b - a for a, b in zip(edges, edges[1:])]


def play(name, runs, messages, slow=0):
    # Invalid tests expect this receiver's chosen error return, [].
    with TemporaryDirectory(dir=HERE) as tmp:
        signal, truth = Path(tmp) / 'signal.txt', Path(tmp) / 'msgs.json'
        with signal.open('w') as f:
            t = 0
            for i, n in enumerate(runs):
                assert n > 0
                print(t, '0' if i % 2 else '10000', file=f)
                t += n
            print(t, '0' if len(runs) % 2 == 0 else '10000', file=f)
        items = [dict(msg=dict(ch=ch, vals=vs), bits=4+12*len(vs)) for ch, vs in messages]
        truth.write_text(json.dumps(items))
        cmd = [sys.executable, '-B', 'stranger/kit/run_receive.py', 'f03b',
               str(signal), str(truth), '--slow', str(slow)]
        result = subprocess.run(cmd, text=True, stdout=subprocess.PIPE)
        if result.returncode:
            print(result.stdout)
            raise SystemExit('failed ' + name)
        print(name, *result.stdout.splitlines()[1:4], sep=' | ', flush=True)


def valid():
    rng = random.Random(0xF03B)
    assert digits(5, [1234]) == [1, 1, 1, 0, 3, 1, 0, 2, 3, 1]
    play('idle', [1000], [])
    play('example', [1] + frame(digits(5, [1234]), 'nominal', rng), [(5, [1234])])
    for mode in ('tight', 'min', 'max', 'fast', 'slow', 'vary'):
        runs, messages = [1], []
        for ch in range(16):
            k = 9 if mode == 'tight' else 1 + ch % 9
            vals = [rng.randrange(4096) for _ in range(k)]
            if ch in (0, 15):
                vals = [4095 if ch else 0] * k
            if ch == 4:
                vals = [0xc30, 3, 0xc00, 0x555, 0xaaa] + vals[5:]
            messages.append((ch, vals))
            runs += frame(digits(ch, vals), mode, rng)
            if ch == 7 and mode == 'vary':
                runs[-1] = 70000
        play(mode, runs, messages)
        if mode in ('tight', 'vary'):
            play(mode + ' SPI delay', runs, messages, slow=220)


def invalid():
    rng = random.Random(7)
    base = frame(digits(5, [1234]), 'nominal', rng)
    for idx, values in ((0, [371, 429]), (1, [87, 113]), (2, [400])):
        for n in values:
            runs = base.copy()
            runs[idx] = n
            play(f'run {idx} = {n}', [2] + runs, [])
    # Keep the period and checksum correct for the nearest legal digit.
    for d, (lo, hi) in enumerate(WINDOWS):
        for width in (lo - 1, hi + 1):
            runs = frame(digits(d * 4, [1234]), 'nominal', rng)
            runs[2:4] = [width, 200 - width]
            play(f'low {width}', [1] + runs, [])
    for p in (185, 215):
        runs = base.copy()
        runs[3] = p - runs[2]
        play(f'period {p}', [1] + runs, [])
    for gap in (592, 593, 599):
        play(f'gap {gap}', [1] + base[:-1] + [gap] + base, [])
    for k in (0, 10):
        play(f'k={k}', [2] + frame(digits(5, [1234]*k), 'nominal', rng), [])
    for delta in (-1, 1):
        data = digits(5, [1234])
        data = data[:-1] if delta < 0 else data + [0]
        play(f'length {len(data)}', [1] + frame(data, 'nominal', rng), [])
    for i in (-1, -2):
        data = digits(5, [1234])
        data[i] ^= 1
        play(f'bad check {i}', [1] + frame(data, 'nominal', rng), [])
    for i in (2, 3):
        play(f'glitch in run {i}', [1] + base[:i] + [3, 1, base[i]-4] + base[i+1:], [])
    play('cut off low', [1] + base[:-1], [])
    play('cut off high', [1] + base[:-1] + [599], [])


if __name__ == '__main__':
    valid()
    invalid()
