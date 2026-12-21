"""Check a run_tx.py trace against the exact, jitter-free 128-clock waveform.

Run from the repository root with python3 stranger/f11b/check.py.
The --slow option uses a separate model run with padded host accesses.
"""

import argparse
import asyncio
import json
from pathlib import Path
import random
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
U = 128


def crc(data):
    c = 0xff
    for byte in data:
        c ^= byte
        for _ in range(8):
            c = ((c << 1) ^ (0x31 if c & 128 else 0)) & 255
    return c


def cells(data):
    n = len(data)
    check = crc([n, *data])
    bits = f"{n:04b}" + "".join(f"{b:08b}" for b in data) + f"{check:08b}"
    bits += '0' * (-len(bits) % 6)
    return [int(bits[i:i+3], 2) for i in range(0, len(bits), 3)]


def verify(changes, start, messages):
    # Project the full pin trace onto just A and B, retaining every edge.
    edges = []
    state = None
    for t, pins in changes:
        v = pins & 3
        if t <= start:
            state = v
        elif v != state:
            if not edges:
                assert state == 3, "bad initial level"
            edges.append((t, v))
            state = v
    assert state == 3, "bad final level"

    pos = 0
    gaps = []
    seen = set()
    for index, data in enumerate(messages):
        t = edges[pos][0]
        if pos:
            gaps.append(t - edges[pos-1][0])
            assert gaps[-1] >= 1000, (index, gaps[-1])
        expected = [(t + i * 4 * U, v) for i, v in enumerate([2, 0, 1, 3])]
        level = 3
        for i, v in enumerate(cells(data)):
            seen.add((i % 2, v))
            lead = t + (18 + 6*i) * U
            expected.append((lead, level ^ (1 << (v >> 2))))
            level ^= 3
            expected.append((lead + (1 + v % 4) * U, level))
        for want in expected:
            assert edges[pos] == want, (index, data, pos, edges[pos], want)
            pos += 1
    assert pos == len(edges), ("extra edges", edges[pos:pos+4])
    print(f"{len(messages)} messages, {pos} edges, {len(seen)}/16 parity/value pairs,"
          f" minimum gap {min(gaps, default=None)} clocks")


def runner(messages):
    with TemporaryDirectory(dir=HERE) as folder:
        source = Path(folder) / "messages.json"
        trace = Path(folder) / "trace.txt"
        source.write_text(json.dumps([{"msg": {"data": d}, "bits": 8*len(d)}
                                      for d in messages]))
        output = subprocess.check_output(
            [sys.executable, "stranger/kit/pio_check.py", "stranger/kit/run_tx.py",
             "f11b", str(source), "--trace", str(trace)], text=True)
        print(output, end="")
        start = int(re.search(r"setup\(\) returned at clock (\d+)", output)[1])
        verify(((int(t), int(v, 16)) for t, v in
                (line.split() for line in trace.read_text().splitlines())), start, messages)


async def slow(messages, clocks):
    from pemu.bench import ModelBench
    import handin

    class SlowBench(ModelBench):
        async def write(self, addr, value):
            await self.run(clocks - 1)
            await super().write(addr, value)

        async def read(self, addr, pop=True):
            await self.run(clocks - 3)
            return await super().read(addr, pop)

    class Record:
        def __init__(self):
            self.changes = []

        def step(self, wires):
            if not self.changes or wires != self.changes[-1][1]:
                self.changes.append((bench.cycles, wires))

    bench = SlowBench()
    trace = bench.monitor(Record())
    await handin.setup(bench)
    start = bench.cycles
    for data in messages:
        await handin.send(bench, {"data": data})
    await handin.finish(bench)
    await bench.run(100_000)
    assert bench.cycles <= 16_000_000
    print(f"{clocks} clocks/access, {bench.cycles} total clocks")
    verify(trace.changes, start, messages)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--slow", type=int, help="clocks/access, requires PYTHONPATH=sw")
    parser.add_argument("--suite", choices=["lengths", "max", "short"], default="lengths")
    args = parser.parse_args()
    assert crc(b"123456789") == 0xf7
    assert cells([167]) == [0, 6, 4, 7, 0, 7, 4, 0]
    rng = random.Random(0xf11b)
    if args.suite == "lengths":
        cases = [[], [167], [0, 255], [0]*3, [255]*4, [170, 85, 170, 85, 170]]
        cases += [[rng.randrange(256) for _ in range(n)] for n in range(6, 16)]
    elif args.suite == "max":
        cases = [[0]*15, [255]*15, list(range(15)), [85, 170]*7 + [85]]
        cases += [[rng.randrange(256) for _ in range(15)] for _ in range(12)]
    else:
        cases = [[], [], [0], [255], [], [167], [], [0, 0], [], [], [], [255, 255], [], [], [], []]
    if args.slow:
        asyncio.run(slow(cases, args.slow))
    else:
        runner(cases)
