"""From the repository root run PYTHONPATH=sw python3 -B stranger/f14b/check.py."""

import asyncio
import json
from pathlib import Path
import random
import re
import subprocess
import sys
import tempfile

from pemu.bench import ModelBench

import handin


HERE = Path(__file__).resolve().parent
GAPS = (60, 135, 210, 285)


def verify(edges, start, end, messages):
    """Decode only A/B, requiring nominal timing even inside the tolerance."""
    assert end <= 16_000_000
    runs = []
    level = None
    since = start
    for t, value in edges:
        v = value & 3
        if t <= start:
            level = v
        elif v != level:
            runs.append((level, t - since))
            since, level = t, v
    runs.append((level, end - since))
    assert runs[0][0] == 0 and runs[0][1] > 0
    assert len(runs) % 2 == 1
    decoded = []
    symbols = []
    for i in range(1, len(runs), 2):
        wire, width = runs[i]
        low, gap = runs[i + 1]
        assert wire == 1 + len(symbols) % 2 and width == 40, (i, runs[i])
        assert low == 0
        if gap < 1500:
            assert gap in GAPS, (i, gap)
            symbols.append(GAPS.index(gap))
            continue
        assert gap >= 2500
        assert 8 <= len(symbols) <= 68 and len(symbols) % 4 == 0
        frame = []
        for j in range(0, len(symbols), 4):
            a, b, c, d = symbols[j:j + 4]
            frame.append(64 * a + 16 * b + 4 * c + d)
        check = frame.pop()
        c = len(frame)
        for byte in frame:
            c = (((c << 1) | (c >> 7)) & 255) ^ byte
        assert check == c, (frame, check, c)
        decoded.append(frame)
        symbols.clear()
    assert not symbols and runs[-1][0] == 0 and runs[-1][1] >= 2500
    assert decoded == messages, (decoded, messages)


def runner(messages):
    with tempfile.TemporaryDirectory(dir=HERE) as folder:
        source = Path(folder) / "messages.json"
        trace = Path(folder) / "trace.txt"
        source.write_text(json.dumps([{"msg": m, "bits": 8 * len(m)} for m in messages]))
        output = subprocess.check_output([
            sys.executable, "-B", "stranger/kit/ablation_check.py",
            "stranger/kit/run_tx.py", "f14b", str(source), "--trace", str(trace),
        ], text=True)
        assert "host rule: OK" in output and "ABLATION RULE: OK" in output
        match = re.search(r"(\d+) clocks, .*setup\(\) returned at clock (\d+)", output)
        end, start = map(int, match.groups())
        edges = [(int(t), int(v, 16)) for t, v in
                 (line.split() for line in trace.read_text().splitlines())]
        verify(edges, start, end, messages)
        print(f"Runner and ablation OK, {len(messages)} messages, {end} clocks", flush=True)


class SlowBench(ModelBench):
    """Pad each model access to a fixed number of clocks to stress FIFO supply."""

    def __init__(self, clocks):
        super().__init__()
        self.clocks = clocks

    async def write(self, addr, value):
        await self.run(self.clocks - 1)
        await super().write(addr, value)

    async def read(self, addr, pop=True):
        await self.run(self.clocks - 3)
        return await super().read(addr, pop)


class Edges:
    def __init__(self):
        self.edges = []
        self.t = 0

    def step(self, wires):
        if not self.edges or self.edges[-1][1] != wires:
            self.edges.append((self.t, wires))
        self.t += 1


async def slow_test(messages, clocks):
    bench = SlowBench(clocks)
    trace = bench.monitor(Edges())
    await handin.setup(bench)
    start = bench.cycles
    for message in messages:
        await handin.send(bench, message)
    await bench.run(100_000)
    verify(trace.edges, start, bench.cycles, messages)
    print(f"Model OK at {clocks} clocks/access, {len(messages)} messages, {bench.cycles} clocks",
          flush=True)


if __name__ == "__main__":
    rng = random.Random(0xF14B)
    mixed = [[rng.randrange(256) for _ in range(n)] for n in range(1, 17)]
    mixed[1] = [18, 196]
    values = [list(range(n, n + 16)) for n in range(0, 256, 16)]
    zeros = [[0] * 16 for _ in range(16)]
    ones = [[255] * 16 for _ in range(16)]
    singles = [[b] for b in (0, 255, 0x55, 0xaa, 0x80, 1, 128, 128,
                             0, 2, 0, 255, 0x55, 0x55, 255, 255)]
    for batch in (mixed, values, zeros, ones, singles):
        runner(batch)
    asyncio.run(slow_test(mixed, 220))
    asyncio.run(slow_test(zeros, 300))
