"""Exercise the error path with the supplied runner. Run from the repo root."""
import json
import os
import subprocess
import sys

from generate import HERE, WINDOWS, frame


def reject(name, runs):
    # Each case has one candidate frame. TASK.md gives no error JSON.
    # Use the valid message as a placeholder so receive sees messages=1.
    clock = 1500
    changes = ['0 0']
    for i, n in enumerate(runs):
        changes.append(f'{clock} {0 if i % 2 else 0x10000:x}')
        clock += n
    if name != 'truncated high':
        changes.append(f'{clock} 0')
    changes.append(f'{clock + 1500} 0')
    signal = HERE / 'bad.txt'
    expected = HERE / 'bad.json'
    signal.write_text('\n'.join(changes) + '\n')
    expected.write_text(json.dumps([dict(msg=[242], bits=8)]))
    try:
        proc = subprocess.run(
            [sys.executable, 'stranger/kit/pio_check.py', 'stranger/kit/run_receive.py',
             'f04a', signal, expected], capture_output=True, text=True,
            env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'))
        ok = all(s in proc.stdout for s in
                 ['returned: []', 'rules: OK', 'PLAIN-PIO RULE: OK'])
        print(name, 'rejected' if ok else proc.stdout + proc.stderr, flush=True)
        return ok
    finally:
        signal.unlink()
        expected.unlink()


def cases():
    base = [50*u for u in frame([242])]
    for cls, (lo, hi) in enumerate(WINDOWS, 1):
        index = base.index(cls*50, 2)
        for duration in (lo-1, hi+1):
            runs = base.copy()
            runs[index] = duration
            yield f'{cls}U at {duration}', runs
    for i, n in ((0, 186), (1, 214), (3, 100), (-1, 100), (-2, 214)):
        runs = base.copy()
        runs[i] = n
        yield f'run {i} at {n}', runs
    yield 'wrong CRC', [50*u for u in frame([242], True)]
    yield 'idle 599', base + [599] + base
    yield 'idle 50', base + [50] + base
    yield 'truncated low', base[:-4]
    yield 'truncated high', base[:-2]
    yield 'fractional byte', [200, 200] + [50]*10 + [200, 200, 50]
    yield 'no payload', [200, 200] + [50]*4 + [200, 200, 50]
    yield 'overlength', [50*u for u in frame([0]*17)]


if __name__ == '__main__':
    results = [reject(name, runs) for name, runs in cases()]
    print(sum(results), 'of', len(results), 'rejected')
    sys.exit(0 if all(results) else 1)
