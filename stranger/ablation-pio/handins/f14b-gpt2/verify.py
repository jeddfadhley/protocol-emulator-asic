"""From the repository root, run PYTHONPATH=sw python3 -B stranger/f14b/verify.py.

The normal tests parse the kit's trace. The extra slow-host test models
the access cost by padding public bench calls. It does not simulate SPI.
"""

import asyncio
import json
from pathlib import Path
import random
import re
import subprocess
import sys

from pemu.bench import ModelBench

import handin


HERE = Path(__file__).resolve().parent


def decode(changes, start, end, expected):
    # Discard all loopback traffic, retaining wire levels at setup return.
    edges = []
    for t, word in changes:
        v = word & 3
        if t <= start:
            edges = [(start, v)]
        elif not edges or v != edges[-1][1]:
            edges.append((t, v))
    assert edges[0] == (start, 0)
    assert edges[-1][1] == 0 and end - edges[-1][0] >= 2500
    assert end <= 16_000_000

    decoded = []
    symbols = []
    pulses = 0
    for i in range(1, len(edges), 2):
        rise, wire = edges[i]
        fall, low = edges[i + 1]
        assert wire == 1 + len(symbols) % 2 and low == 0, (rise, wire, low)
        assert fall - rise == 40, (rise, fall)
        pulses += 1
        next_rise = edges[i + 2][0] if i + 2 < len(edges) else end
        gap = next_rise - fall
        if gap < 1500:
            assert gap in (60, 135, 210, 285), (fall, gap)
            symbols.append((gap - 60) // 75)
            continue

        assert gap >= 2500, (fall, gap)
        assert 8 <= len(symbols) <= 68 and len(symbols) % 4 == 0
        frame = []
        for j in range(0, len(symbols), 4):
            a, b, c, d = symbols[j:j+4]
            frame.append(64*a + 16*b + 4*c + d)
        check = frame.pop()
        c = len(frame)
        for byte in frame:
            c = (((c << 1) | (c >> 7)) & 255) ^ byte
        assert check == c, (frame, check, c)
        decoded.append(frame)
        symbols.clear()
    assert decoded == expected, (decoded, expected)
    print(f"Matched {len(decoded)} messages, {pulses} nominal pulses, {end} clocks")


def run_kit(msgs):
    inputs = HERE / "messages.json"
    trace = HERE / "trace.txt"
    inputs.write_text(json.dumps([dict(msg=m, bits=8*len(m)) for m in msgs]))
    result = subprocess.run(
        [sys.executable, "-B", "stranger/kit/pio_check.py", "stranger/kit/run_tx.py",
         "f14b", str(inputs), "--trace", str(trace)], check=True, text=True,
        stdout=subprocess.PIPE)
    print(result.stdout)
    assert "host rule: OK" in result.stdout and "PLAIN-PIO RULE: OK" in result.stdout
    end, start = map(int, re.search(
        r"(\d+) clocks, .*?setup\(\) returned at clock (\d+)", result.stdout).groups())
    changes = [(int(t), int(v, 16)) for t, v in
               (line.split() for line in trace.read_text().splitlines())]
    decode(changes, start, end, msgs)


class SlowBench(ModelBench):
    def __init__(self, clocks):
        super().__init__()
        self.cost = clocks

    async def write(self, addr, value):
        await self.run(self.cost - 1)
        await super().write(addr, value)

    async def read(self, addr, pop=True):
        value = await super().read(addr, pop)
        await self.run(self.cost - 3)
        return value


class Wires:
    def __init__(self):
        self.changes = []
        self.clock = 0

    def step(self, value):
        if not self.changes or value & 3 != self.changes[-1][1]:
            self.changes.append((self.clock, value & 3))
        self.clock += 1


async def slow_test(msgs, clocks):
    print(f"Model with {clocks} clocks per register access")
    bench = SlowBench(clocks)
    wires = bench.monitor(Wires())
    await handin.setup(bench)
    start = bench.cycles
    for msg in msgs:
        await handin.send(bench, msg)
    await handin.finish(bench)
    await bench.run(100_000)
    decode(wires.changes, start, bench.cycles, msgs)


if __name__ == "__main__":
    rng = random.Random(0xf14b)
    lengths = [[0], [18, 196]] + [[rng.randrange(256) for _ in range(n)]
                                 for n in range(3, 14)]
    lengths.extend([[85]*14, [170]*15, [255]*16])
    sweep = [list(range(i, i + 16)) for i in range(0, 256, 16)]
    fastest = [[0]*16 for _ in range(16)]
    run_kit(lengths)
    run_kit(sweep)
    run_kit(fastest)
    asyncio.run(slow_test(fastest, 220))
    asyncio.run(slow_test(lengths, 204))
    asyncio.run(slow_test([[255]*16 for _ in range(16)], 220))
