"""Generate SQUISH captures and run from the repository root with python3 -B."""
import json
from pathlib import Path
import random
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def lengths(message):
    n = 12
    yield n
    for byte in message:
        for i in reversed(range(8)):
            n += 1 if byte & (1 << i) else -1
            yield n
            if n == 8 or n == 16:
                n = 12
                yield n


def encode(messages, jitter=0, gap=250, seed=18):
    rng = random.Random(seed)
    spans = []
    for msg in messages:
        if spans:
            spans.append(gap if gap is not None else rng.randint(250, 1500))
        for n in lengths(msg):
            spans.append(n * 5 + (jitter if jitter is not None else rng.randint(-1, 1)))
    return spans


def check(name, messages, spans, *, idle=0, first=1, tail=250, slow=0):
    signal = HERE / 'SIGNAL.txt'
    expected = HERE / 'MSGS.json'
    level = idle << 16
    with signal.open('w') as f:
        print(0, format(level, 'x'), file=f)
        t = first
        if spans is not None:
            for d in [0] + spans:
                t += d
                level ^= 1 << 16
                print(t, format(level, 'x'), file=f)
        print(t + tail, format(level, 'x'), file=f)
    expected.write_text(json.dumps([dict(msg=m, bits=8*len(m)) for m in messages]))
    cmd = [sys.executable, '-B', 'stranger/kit/run_receive.py', 'squish-rx',
           str(signal), str(expected), '--slow', str(slow)]
    result = subprocess.run(cmd, capture_output=True, text=True)
    print(name, *result.stdout.splitlines()[1:], flush=True)
    if result.returncode:
        print(result.stdout, result.stderr)
        raise SystemExit(1)


def main():
    demo = [[240], [180]]
    assert encode(demo) == [60,65,70,75,80,60,55,50,45,40,60,250,60,65,60,65,70,65,70,65,60]
    check('examples', demo, encode(demo))
    check('examples slow', demo, encode(demo), idle=1, slow=220)


    check('still', [], None, idle=1)
    rng = random.Random(490)
    mixed = [[rng.randrange(256) for _ in range(k)] for k in range(1, 17)]
    check('variable', mixed, encode(mixed, None, None), idle=1, first=17)
    check('variable slow', mixed, encode(mixed, None, None, 93), slow=220)
    all_bytes = [list(range(i, i + 16)) for i in range(0, 256, 16)]
    check('all bytes fast', all_bytes, encode(all_bytes, -1), slow=220)
    walls = [[v] * 16 for v in [0, 255, 240, 15, 85, 170, 3, 252]] * 2
    check('walls slow', walls, encode(walls, 1), idle=1)
    check('time wrap', demo, encode(demo, None, 65536 + 60), first=63400)
    check('odd flips', [[245]] * 8, encode([[245]] * 8, -1), idle=1)
    check('all long', all_bytes, encode(all_bytes, 1), idle=1, slow=220)
    valid = encode([[240]])
    for name, spans in [
        ('lone', []), ('empty', [60]), ('wrong reference', [62] + valid[1:]),
        ('wrong step', [60, 60] + valid[2:]), ('wrong snap', valid[:-1] + [55]),
        ('no snap', valid[:-1]), ('partial', valid[:-2]),
        ('too long', encode([[0] * 17])), ('runt high', [1, 1] + valid),
        ('runt low', [60, 1, 1] + valid[1:]), ('timing hole', [60, 63] + valid[2:])
    ]:
        check(name, [], spans)
    for d in (33, 34, 35, 36, 38):
        # Split the reference, leaving the remainder of the waveform intact.
        for idle in (0, 1):
            check(f'glitch {d} idle {idle}', [], [d, 1, 59-d] + valid[1:], idle=idle)
    for gap in (82, 200, 242, 243, 248, 249):
        check('gap %d' % gap, [], encode(demo, gap=gap), idle=gap % 2)
    check('cut off', [], valid, tail=249)
    check('cut off slow', [], valid, tail=249, slow=220)


if __name__ == '__main__':
    main()
