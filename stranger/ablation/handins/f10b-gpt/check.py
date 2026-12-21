"""From the repository root run PYTHONPATH=sw python3 -B stranger/f10b/check.py."""

import asyncio
import json
from pathlib import Path
import random
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from pemu.bench import ModelBench
import handin


def decode(changes, start, end):
    """Check all four wires, using the exact nominal intervals of this sender."""
    previous = None
    frames = []
    for clock, value in changes:
        value &= 15
        if clock <= start:
            previous = value
            continue
        if not frames:
            assert previous == 15
        if value == previous:
            continue
        delta = value ^ previous
        assert delta in (1, 2, 4, 8), (clock, previous, value)
        previous = value
        if frames:
            gap = clock - frames[-1][-1][0]
            if gap >= 400:
                assert gap == 1500, (clock, gap)
                frames.append([])
            else:
                expected = 40 if len(frames[-1]) % 4 else 100
                assert gap == expected, (clock, gap, expected)
        else:
            frames.append([])
        frames[-1].append((clock, delta.bit_length() - 1))
    assert previous == 15
    if frames:
        assert end - frames[-1][-1][0] >= 400
    result = []
    for frame in frames:
        assert 24 <= len(frame) <= 144 and len(frame) % 8 == 0
        symbols = []
        for i in range(0, len(frame), 4):
            remaining = list(range(4))
            rank = 0
            for (_, wire), weight in zip(frame[i:i+4], (6, 2, 1, 0)):
                rank += remaining.index(wire) * weight
                remaining.remove(wire)
            symbols.append(rank)
        assert symbols[0] == 23 and symbols[-1] == 18
        assert max(symbols[1:-1]) < 16
        values = [16 * a + b for a, b in zip(symbols[1:-1:2], symbols[2:-1:2])]
        check = values.pop()
        total = 7 + sum(i*b for i, b in enumerate(values, 1))
        assert check == total % 251, (values, total, check, total % 251)
        result.append(dict(tag=values[0], data=values[1:]))
    return result


def runner(messages):
    items = [dict(msg=m, bits=8*(1+len(m['data']))) for m in messages]
    with TemporaryDirectory(dir=handin.HERE) as directory:
        source = Path(directory) / 'messages.json'
        trace = Path(directory) / 'trace.txt'
        source.write_text(json.dumps(items))
        log = subprocess.check_output([
            sys.executable, '-B', 'stranger/kit/ablation_check.py',
            'stranger/kit/run_tx.py', 'f10b', str(source), '--trace', str(trace)
        ], text=True)
        print(log, end='')
        assert 'host rule: OK' in log and 'ABLATION RULE: OK' in log
        end, start = map(int, re.search(
            r'(\d+) clocks, .*setup\(\) returned at clock (\d+)', log).groups())
        changes = [(int(t), int(v, 16)) for t, v in
                   (line.split() for line in trace.read_text().splitlines())]
        assert decode(changes, start, end) == messages
        print(f'Checked {len(messages)} messages from runner trace')


class SlowBench(ModelBench):
    """Approximate the SPI access time using public model bench calls."""

    def __init__(self, clocks):
        super().__init__()
        self.clocks = clocks

    async def write(self, addr, value):
        await self.run(self.clocks - 1)
        await super().write(addr, value)

    async def read(self, addr, pop=True):
        value = await super().read(addr, pop)
        await self.run(self.clocks - 3)
        return value


class Trace:
    def __init__(self):
        self.changes = []
        self.clock = 0

    def step(self, wires):
        if not self.changes or wires != self.changes[-1][1]:
            self.changes.append((self.clock, wires))
        self.clock += 1


async def slow(messages, clocks):
    bench = SlowBench(clocks)
    trace = bench.monitor(Trace())
    await handin.setup(bench)
    start = bench.cycles
    for message in messages:
        await handin.send(bench, message)
    await bench.run(100_000)
    assert bench.cycles <= 16_000_000
    assert decode(trace.changes, start, bench.cycles) == messages
    print(f'Checked {len(messages)} messages at {clocks} clocks/access in {bench.cycles} clocks')


if __name__ == '__main__':
    rng = random.Random(104)
    mixed = [dict(tag=0, data=[]), dict(tag=5, data=[200])]
    for n in range(2, 15):
        mixed.append(dict(tag=rng.randrange(256), data=[rng.randrange(256) for _ in range(n)]))
    mixed.append(dict(tag=255, data=[255]*15))
    sweep = [dict(tag=t, data=list(range(t+1, t+16))) for t in range(0, 256, 16)]
    # Accumulator values around multiples of 251 and the byte boundary.
    boundaries = [dict(tag=t, data=[]) for t in (243, 244, 245, 248, 249, 250, 255, 0)]
    boundaries += [dict(tag=t, data=[255]*15) for t in (0, 1, 2, 3, 4, 5, 6, 7)]
    # Construct 16-byte messages that exercise the conditional subtractions.
    # Positions 2 through 16 all carry the same byte, with weights summing to 135.
    reductions = []
    for hi, folded in [(30, 251), (80, 502), (120, 753), (134, 924)]:
        for diff in (-2, -1, 0, 1):
            lo = folded + diff - 5*hi
            data, tag = divmod(hi*256 + lo - 7, 135)
            assert 0 <= lo <= 255 and 0 <= data <= 255
            reductions.append(dict(tag=tag, data=[data]*15))
    for cases in (mixed, sweep, boundaries, reductions, []):
        runner(cases)
    for access in (204, 220, 260):
        asyncio.run(slow(sweep + mixed + boundaries, access))
