"""Local trace checks. Run from the repository root with python3 stranger/f10b/verify.py."""
import itertools
import json
import random
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ORDERS = list(itertools.permutations(range(4)))


def check(changes, start, end, msgs):
    frames = []
    prev = None
    for t, value in changes:
        q = value & 15
        if t <= start:
            prev = q
            continue
        if q == prev:
            continue
        if not frames:
            assert prev == 15
        diff = q ^ prev
        assert diff in (1, 2, 4, 8), (t, prev, q)
        if not frames or t - frames[-1][-1][0] >= 400:
            frames.append([])
        frames[-1].append((t, diff.bit_length() - 1))
        prev = q
    assert prev == 15 and (not frames or end - frames[-1][-1][0] >= 400)
    assert len(frames) == len(msgs), (len(frames), len(msgs))
    inside, between = set(), set()
    for frame, msg in zip(frames, msgs):
        assert len(frame) in range(24, 145, 8)
        for j in range(1, len(frame)):
            delta = frame[j][0] - frame[j-1][0]
            if j % 4:
                assert 32 <= delta <= 48, (frame[j], delta)
                inside.add(delta)
            else:
                assert 80 <= delta <= 120, (frame[j], delta)
                between.add(delta)
        values = [ORDERS.index(tuple(w for t, w in frame[j:j+4]))
                  for j in range(0, len(frame), 4)]
        assert values[0] == 23 and values[-1] == 18 and max(values[1:-1]) < 16
        octets = [16 * a + b for a, b in zip(values[1:-1:2], values[2:-1:2])]
        check_byte = octets.pop()
        assert check_byte == (7 + sum(i * b for i, b in enumerate(octets, 1))) % 251
        assert msg == dict(tag=octets[0], data=octets[1:]), (msg, values)
    print(len(frames), 'frames decoded, internal spacings', sorted(inside),
          'group spacings', sorted(between))


def cases():
    rng = random.Random(10)
    for n in range(1, 17):
        yield dict(tag=rng.randrange(256), data=[rng.randrange(256) for _ in range(n-1)])
    for b in (0, 255, 250, 251):
        yield dict(tag=b, data=[b]*15)
    for b in range(0, 256, 16):
        yield dict(tag=b, data=list(range(b+1, b+16)))
    for b in (0, 1, 243, 244, 245, 250, 251, 255):
        yield dict(tag=b, data=[])
    yield dict(tag=5, data=[200])


def run(msgs):
    inputs, trace = HERE / "cases.json", HERE / "out.txt"
    inputs.write_text(json.dumps([dict(msg=m, bits=8*(1+len(m["data"]))) for m in msgs]))
    out = subprocess.check_output(
        [sys.executable, 'stranger/kit/pio_check.py', 'stranger/kit/run_tx.py',
         'f10b', str(inputs), '--trace', str(trace)], text=True)
    print(out)
    assert 'host rule: OK' in out and 'PLAIN-PIO RULE: OK' in out
    end, start = map(int, re.search(r'(\d+) clocks, .*returned at clock (\d+)', out).groups())
    check([(int(t), int(v, 16)) for t, v in map(str.split, trace.read_text().splitlines())],
          start, end, msgs)


if __name__ == '__main__':
    run(list(cases()))
