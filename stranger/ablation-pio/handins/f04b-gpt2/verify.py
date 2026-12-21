"""Local tests only. See NOTES.md for commands. The runner never imports this."""
import argparse
import asyncio
import json
import random


def cases(suite):
    if suite == 'idle':
        return
    if suite == 'fast':
        for _ in range(16):
            yield 15, [255] * 15
        return
    if suite == 'headers':
        rng = random.Random(0xf04b)
        headers = [(a, [rng.randrange(256) for _ in range(n)])
                   for a in range(16) for n in range(16)]
        rng.shuffle(headers)
        yield from headers
        return
    rng = random.Random(404)
    yield 5, [128]
    yield 0, []
    yield 15, [255] * 15
    yield 0, [0] * 15
    yield 7, [127] * 15
    yield 8, [128] * 15
    yield 1, [0, 1, 2, 3, 4, 8, 16, 32, 64, 128, 254, 255, 170, 85, 0]
    yield 15, []
    for n in range(16):
        yield 15 - n, [rng.randrange(256) for _ in range(n)]
    for first in range(0, 256, 15):
        yield rng.randrange(16), list(range(first, min(first + 15, 256)))


def decode(steps):
    assert steps[:4] == 'FFFF'
    start = steps.index('RRRR', 4)
    end = start + 4
    while end < len(steps) and steps[end] == 'R':
        end += 1
    park = len(steps) - end
    assert park <= 3 and steps[end:] == 'F' * park
    bits = []
    zeros = 0
    for step in steps[4:end-4]:
        if zeros == 3:
            assert step == 'F'
            zeros = 0
            continue
        bits.append(int(step == 'F'))
        zeros = 0 if step == 'F' else zeros + 1
    assert zeros != 3 and len(bits) >= 16 and len(bits) % 8 == 0
    frame = [sum(b << k for k, b in enumerate(bits[i:i+8]))
             for i in range(0, len(bits), 8)]
    h = frame[0]
    assert h & 15 == len(frame) - 2
    c = 0
    for b in frame[:-1]:
        c = (((c << 1) | (c >> 7)) + b) & 255
    assert frame[-1] == c, frame
    return dict(addr=h >> 4, data=frame[1:-1]), park


def verify(msgs, changes, begin, end):
    state = 3
    last = None
    frames = []
    first_states = []
    gaps = []
    cycle = [3, 2, 0, 1]  # B is the high bit
    for t, v in changes:
        v &= 3
        if t <= begin:
            state = v
            continue
        if v == state:
            continue
        assert (v ^ state) in (1, 2), (t, state, v)
        if last is None or t - last >= 500:
            assert state == 3
            gaps.append(t - (begin if last is None else last))
            frames.append('')
        else:
            assert t - last == 50, (t, last, len(frames))
        frames[-1] += 'F' if cycle[(cycle.index(state)+1) % 4] == v else 'R'
        if len(frames) == 1:
            first_states.append(f'{v & 1}{v >> 1}')
        last, state = t, v
    assert state == 3
    gaps.append(end - (begin if last is None else last))
    assert min(gaps) >= 1500, gaps
    result = [decode(f) for f in frames]
    assert [m for m, _ in result] == msgs
    if msgs and msgs[0] == dict(addr=5, data=[128]):
        # The header's trailing R is the first of the next run of three.
        assert frames[0] == 'FFFF FRRRFFRFR RRFRRRFRRF RFRRRFFRR RRRR'.replace(' ', '')
        assert first_states == (
            '01 00 10 11  01 11 10 00 10 11 10 11 10  00 01 00 01 11 10 11 10 00 10 '
            '00 10 00 01 11 01 00 01 11  10 00 01 11'
        ).split()
    print(len(frames), 'frames,', sum(map(len, frames)), 'edges, minimum idle',
          min(gaps), 'clocks, parking lengths', sorted({p for _, p in result}))


async def slow(msgs, clocks):
    # Approximate slow SPI accesses using only public bench calls.
    from pemu.bench import ModelBench
    import handin

    class SlowBench(ModelBench):
        async def write(self, addr, value):
            await self.run(clocks - 1)
            await super().write(addr, value)

        async def read(self, addr, pop=True):
            value = await super().read(addr, pop)
            await self.run(clocks - 3)
            return value

    class Recorder:
        def __init__(self):
            self.changes = []

        def step(self, wires):
            if not self.changes or self.changes[-1][1] != wires & 3:
                self.changes.append((bench.cycles, wires & 3))

    bench = SlowBench()
    rec = bench.monitor(Recorder())
    await handin.setup(bench)
    begin = bench.cycles
    for msg in msgs:
        await handin.send(bench, msg)
    await bench.run(100000)
    verify(msgs, rec.changes, begin, bench.cycles)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('messages')
    parser.add_argument('--make', choices=['mixed', 'headers', 'fast', 'idle'])
    parser.add_argument('--slow', type=int)
    parser.add_argument('--trace')
    parser.add_argument('--begin', type=int)
    parser.add_argument('--end', type=int)
    args = parser.parse_args()
    if args.make:
        with open(args.messages, 'w') as f:
            json.dump([dict(msg=dict(addr=a, data=d), bits=4+8*len(d))
                       for a, d in cases(args.make)], f)
    with open(args.messages) as f:
        messages = [it['msg'] for it in json.load(f)]
    if args.trace:
        with open(args.trace) as f:
            verify(messages, ((int(t), int(v, 16)) for t, v in
                              (line.split() for line in f)), args.begin, args.end)
    if args.slow:
        asyncio.run(slow(messages, args.slow))
