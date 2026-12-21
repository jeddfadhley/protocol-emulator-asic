"""Local sender and receiver checks. Run from the repository root with
PYTHONPATH=sw:stranger/kit python3 stranger/g10/check.py
Add --files to write a 16-message case for run_receive.py.
"""
import asyncio
import itertools
import json
from pathlib import Path
import random
import sys

import handin
import rxcommon
from run_receive import SlowBench
from pemu.bench import ModelBench

EXAMPLE = [[0, 5, 13], [1, 3, 2], [2, 7, 9], [4, 6, 7]]
HIGH = 1 << 16


def pairings(sockets):
    if not sockets:
        yield []
        return
    a, *rest = sockets
    for b in rest:
        for pairs in pairings([x for x in rest if x != b]):
            yield [(a, b)] + pairs


def frame(msg):
    nibbles = [None] * 8
    for label, (a, b, s) in enumerate(msg):
        nibbles[a] = label * 4 + s // 4
        nibbles[b] = label * 4 + s % 4
    return serialize(nibbles)


def serialize(nibbles):
    bits = []
    for lo, hi in zip(nibbles[::2], nibbles[1::2]):
        byte = hi * 16 + lo
        bits.extend([0] + [(byte >> i) & 1 for i in range(8)] + [1])
    return bits + [1] * 10


def runs(bits, timing='nominal', seed=0):
    rng = random.Random(seed)
    t = prev = 0
    period = {'fast': 196, 'slow': 204, 'jitter': rng.uniform(196, 204)}.get(timing, 200)
    result = []
    for level, group in itertools.groupby(bits):
        k = len(list(group))
        assert level == len(result) % 2
        t += k
        if timing in ('low', 'high', 'independent'):
            lo, hi = 196*k - 4, 204*k + 4
            n = {'low': lo, 'high': hi, 'independent': rng.randint(lo, hi)}[timing]
        else:
            jitter = {'fast': -2 if level else 2, 'slow': 2 if level else -2,
                      'jitter': rng.randint(-2, 2)}.get(timing, 0)
            edge = round(t * period) + jitter
            n = edge - prev
            prev = edge
        result.append(n)
    return result


def changes(durations):
    yield 0, HIGH
    t = 1
    level = HIGH
    for n in durations:
        level ^= HIGH
        yield t, level
        t += n
    yield t, level


def to_files(msgs, timing):
    folder = Path(__file__).parent
    lines = changes(runs(sum(map(frame, msgs), []), timing, 109))
    (folder / 'signal.txt').write_text(''.join(f'{t} {v:x}\n' for t, v in lines))
    (folder / 'msgs.json').write_text(json.dumps([dict(msg=m, bits=23) for m in msgs]))


async def check(name, durations, msgs, *, lead=1, error=False, slow=0):
    samples = [HIGH] * lead
    for i, n in enumerate(durations):
        samples.extend([HIGH * (i % 2)] * n)
    bench = SlowBench(slow) if slow else ModelBench()
    k = len(msgs)
    got, rep = await rxcommon.run(bench, samples, HIGH, handin, k, 28*k+64, 7*k+16)
    flags = await bench.flags()
    assert bool(flags & handin.ERROR) == error and got == msgs and not rep['problems'], (
        name, got, msgs, flags, rep)
    print(name, 'OK', len(samples), 'clocks, reads', rep['reads'], 'writes', rep['writes'], flush=True)


def cases():
    rng = random.Random(123)
    pairs = list(pairings(range(8)))
    rng.shuffle(pairs)
    assert len(pairs) == 105
    msgs = [[[a, b, rng.randrange(16)] for a, b in pairs_i] for pairs_i in pairs]
    msgs.extend([[[a, b, s] for a, b in pairs[0]] for s in [0, 15, 5, 10]])
    msgs.extend([EXAMPLE, [[0, 1, 0], [2, 3, 0], [4, 5, 0], [6, 7, 15]],
                 [[0, 4, 0], [1, 5, 0], [2, 6, 0], [3, 7, 0]]])
    return msgs


async def positives():
    msgs = cases()
    for i, timing in enumerate(['nominal', 'fast', 'slow', 'low', 'high', 'jitter', 'independent']):
        group = msgs[i*16:i*16+16]
        d = runs(sum(map(frame, group), []), timing, 17 + i)
        await check(timing, d, group, lead=1 + i*13)
    d = runs(frame(EXAMPLE))
    assert [sum(d[:i]) // 50 for i in range(len(d))] == [
        0,4,12,28,32,36,40,48,52,56,60,64,72,76,80,84,88,92,104,116,120,124,144,152]
    await check('long idles', d[:-1] + [65536], [EXAMPLE], lead=65536)
    await check('final minimum', d[:-1] + [2348], [EXAMPLE])


async def boundaries():
    # Force the merged high at the frame boundary to span 11..19 bits.
    msgs = [
        [[0,7,11], [1,6,10], [2,3,0], [4,5,11]],
        [[0,4,0], [1,5,0], [2,7,0], [3,6,0]],
        [[0,1,0], [2,3,0], [4,5,0], [6,7,0]],
        [[0,1,0], [2,3,0], [4,5,0], [6,7,2]],
        [[0,6,0], [1,2,0], [3,4,0], [5,7,3]],
        [[0,1,0], [2,3,0], [4,6,0], [5,7,3]],
    ]
    msgs += [[[0,1,0], [2,3,0], [4,5,0], [6,7,s]] for s in (3, 11, 15)]
    msgs.insert(0, [[0,4,0], [1,2,4], [3,5,14], [6,7,6]])
    msgs.append(EXAMPLE)
    bits = sum(map(frame, msgs), [])
    assert {n // 200 for n in runs(bits)[:-1]} == set(range(1, 20)) - {10}
    for timing in ('low', 'high'):
        await check('all widths ' + timing, runs(bits, timing), msgs)
    pair = frame(msgs[-2]) + frame(EXAMPLE)
    for bad in (196*19-5, 204*19+5):
        d = runs(pair)
        d[d.index(3800)] = bad
        await check('bad merged high ' + str(bad), d, [], error=True)
    d = runs(frame(msgs[-2]), 'low')
    await check('19-bit final minimum', d, [msgs[-2]], slow=220)
    d[-1] -= 1
    await check('19-bit final short', d, [], error=True, slow=220)


async def negatives():
    d = runs(frame(EXAMPLE))
    await check('all high', [], [])
    bad = {
        'final one short': d[:-1] + [2347],
        'ends low': d[:-1],
        'partial': d[:4],
        'short low': [191] + d[1:],
        'long low': [209] + d[1:],
        'short high': [200, 387] + d[2:],
        'long high': [200, 413] + d[2:],
        'low wrap': [65536 + 200] + d[1:],
        'high wrap': [200, 65536 + 400] + d[2:],
        'one-clock high': [1, 1, 198] + d[1:],
        'one-clock low': [200, 1, 1, 398] + d[2:],
        'bad label order': runs(serialize([0, 8, 4, 4, 8, 0, 12, 12])),
        'third occurrence': runs(serialize([0, 4, 8, 4, 12, 0, 0, 8])),
    }
    for pos in (10, 19, 30, 39, 42, 49):
        bits = frame(EXAMPLE) * 2
        bits[pos] ^= 1
        bad[f'slot {pos}'] = runs(bits)
    for name, ds in bad.items():
        await check(name, ds, [], error=True)
    await check('no initial high', d, [], lead=0, error=True)
    await check('discard good prefix', d + bad['third occurrence'], [], error=True)


if __name__ == '__main__':
    if '--files' in sys.argv:
        to_files(cases()[-16:], 'low' if '--low' in sys.argv else 'jitter')
    else:
        asyncio.run(positives())
        asyncio.run(negatives())
        asyncio.run(boundaries())
