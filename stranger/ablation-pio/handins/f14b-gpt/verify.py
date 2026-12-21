"""Run from the repository root with PYTHONPATH=sw python3 -B stranger/f14b/verify.py."""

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


def decode(changes, start, end):
    """Merge changes outside A/B and check the stricter nominal durations."""
    edges = []
    for t, value in changes:
        v = value & 3
        if t <= start:
            edges = [(start, v)]
        elif t < end and v != edges[-1][1]:
            edges.append((t, v))
    assert edges[0] == (start, 0) and edges[-1][1] == 0
    edges.append((end, None))
    messages = []
    gaps = []
    expect_pulse = True
    for (t, v), (after, _) in zip(edges[1:], edges[2:]):
        width = after - t
        if expect_pulse:
            assert (v, width) == (1 + len(gaps) % 2, 40), (t, v, width)
            expect_pulse = False
            continue
        assert v == 0, (t, v)
        expect_pulse = True
        if width < 1500:
            gaps.append((60, 135, 210, 285).index(width))
            continue

        assert width >= 2500
        assert 8 <= len(gaps) <= 68 and len(gaps) % 4 == 0
        frame = []
        for i in range(0, len(gaps), 4):
            a, b, c, d = gaps[i:i+4]
            frame.append(a * 64 + b * 16 + c * 4 + d)
        sent_check = frame.pop()
        check = len(frame)
        for b in frame:
            check = (((check << 1) | (check >> 7)) & 255) ^ b
        assert check == sent_check, (frame, check, sent_check)
        messages.append(frame)
        gaps.clear()
    assert expect_pulse and not gaps
    return messages


def run_kit(messages):
    with tempfile.TemporaryDirectory(dir=HERE) as folder:
        inputs = Path(folder) / "input.json"
        trace = Path(folder) / "trace.txt"
        inputs.write_text(json.dumps([dict(msg=m, bits=8*len(m)) for m in messages]))
        log = subprocess.check_output([
            sys.executable, "-B", "stranger/kit/pio_check.py", "stranger/kit/run_tx.py",
            "f14b", str(inputs), "--trace", str(trace),
        ], text=True)
        assert "PLAIN-PIO RULE: OK" in log and "host rule: OK" in log
        end, start = map(int, re.search(r"(\d+) clocks, .* at clock (\d+)", log).groups())
        changes = [(int(t), int(v, 16)) for t, v in
                   (line.split() for line in trace.read_text().splitlines())]
        assert decode(changes, start, end) == messages
        print(f"Kit + PIO rule: {len(messages)} frames OK in {end} clocks")


class SlowBench(ModelBench):
    """Add idle clocks between accesses to model SPI bandwidth only."""

    async def write(self, addr, value):
        await self.run(self.cost - 1)
        await super().write(addr, value)

    async def read(self, addr, pop=True):
        result = await super().read(addr, pop)
        await self.run(self.cost - 3)
        return result


class Capture:
    def __init__(self):
        self.t = 0
        self.changes = []

    def step(self, wires):
        if not self.changes or wires != self.changes[-1][1]:
            self.changes.append((self.t, wires))
        self.t += 1


async def run_slow(messages, cost):
    bench = SlowBench()
    bench.cost = cost
    capture = bench.monitor(Capture())
    await handin.setup(bench)
    start = bench.cycles
    for msg in messages:
        await handin.send(bench, msg)
    await bench.run(100_000)
    assert bench.cycles <= 16_000_000
    assert decode(capture.changes, start, bench.cycles) == messages
    print(f"{cost} clocks/access: {len(messages)} frames OK in {bench.cycles} clocks")


if __name__ == "__main__":
    rng = random.Random(0xF14B)
    lengths = [[rng.randrange(256) for _ in range(n)] for n in range(1, 17)]
    lengths[1] = [18, 196]
    values = [list(range(i, i + 16)) for i in range(0, 256, 16)]
    extremes = [[0] * 16, [255] * 16, [0] * 15, [255] * 15,
                [0], [255], [128, 1] * 8, [0x55, 0xaa] * 8]
    for batch in (lengths, values, extremes, [[255] * 16] * 16):
        run_kit(batch)
    for cost in (204, 220, 300):
        asyncio.run(run_slow(extremes, cost))
