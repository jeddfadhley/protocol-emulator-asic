"""From the repository root, PYTHONPATH=sw python3 -B stranger/f11b/check.py"""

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
UNIT = 128


def crc(data):
    c = 255
    for byte in data:
        c ^= byte
        for _ in range(8):
            c = ((c << 1) ^ (0x31 if c & 128 else 0)) & 255
    return c


def cases():
    rng = random.Random(1)
    lengths = [[], [167]]
    lengths.extend([rng.randrange(256) for _ in range(n)] for n in range(2, 16))
    lengths[9] = list(b"123456789")
    full = [[0] * 15, [255] * 15, [170, 85] * 7 + [170],
            [1 << i for i in range(8)] + [128 >> i for i in range(1, 8)]]
    full.extend([rng.randrange(256) for _ in range(15)] for _ in range(12))
    return lengths, full


def expected(data, coverage):
    """Yield (clock offset, new AB pin word) for every edge."""
    for k, level in enumerate([2, 0, 1, 3]):
        yield 4 * k * UNIT, level

    n = len(data)
    bits = f"{n:04b}" + "".join(f"{b:08b}" for b in data)
    check = crc([n, *data])

    # Count the software LFSR transitions exercised, excluding implicit zeros.
    c = 0xDE
    for b in bits:
        coverage.add((c, int(b)))
        c = ((c << 1) & 255) ^ (0x31 if (c >> 7) ^ int(b) else 0)
    assert c == check

    bits += f"{check:08b}"
    bits += "0" * (-len(bits) % 6)
    for i in range(0, len(bits), 3):
        v = int(bits[i:i+3], 2)
        t = (18 + 6 * (i // 3)) * UNIT
        level ^= 1 << (v >> 2)
        yield t, level
        level ^= 1 << (1 - (v >> 2))
        yield t + (1 + v % 4) * UNIT, level
    assert level == 3


def verify(rows, changes, start):
    level = None
    edges = []
    for t, value in changes:
        if t > start and value & 3 != level:
            edges.append((t, value & 3))
        if t <= start:
            assert value & 3 == 3
        level = value & 3
    coverage = set()
    idx = 0
    gaps = []
    for number, row in enumerate(rows):
        base = edges[idx][0]
        if idx:
            gaps.append(base - edges[idx-1][0])
        for offset, value in expected(row, coverage):
            assert edges[idx] == (base + offset, value), (
                number, row, idx, edges[idx], (base + offset, value))
            idx += 1
    assert idx == len(edges) and level == 3
    assert min(gaps) >= 1000
    print(f"{idx} exact edges, minimum gap {min(gaps)} clocks")
    return coverage


def runner(rows):
    with tempfile.TemporaryDirectory(dir=HERE) as folder:
        source = Path(folder) / "messages.json"
        trace = Path(folder) / "changes.txt"
        source.write_text(json.dumps([{"msg": {"data": row}, "bits": 8 * len(row)}
                                      for row in rows]))
        report = subprocess.check_output([
            sys.executable, "-B", "stranger/kit/ablation_check.py",
            "stranger/kit/run_tx.py", "f11b", str(source), "--trace", str(trace)
        ], text=True)
        print(report, end="")
        assert "host rule: OK" in report and "ABLATION RULE: OK" in report
        start = int(re.search(r"setup\(\) returned at clock (\d+)", report)[1])
        changes = [(int(t), int(v, 16)) for t, v in
                   (line.split() for line in trace.read_text().splitlines())]
        return verify(rows, changes, start)


class PacedBench(ModelBench):
    """Allow 220 model clocks per host access to approximate SPI pacing."""

    async def write(self, addr, value):
        await self.run(219)
        await super().write(addr, value)

    async def read(self, addr, pop=True):
        await self.run(217)
        return await super().read(addr, pop)


class Capture:
    def __init__(self):
        self.changes = []
        self.clock = 0

    def step(self, wires):
        if not self.changes or wires != self.changes[-1][1]:
            self.changes.append((self.clock, wires))
        self.clock += 1


async def paced(rows):
    bench = PacedBench()
    capture = bench.monitor(Capture())
    await handin.setup(bench)
    start = bench.cycles
    for row in rows:
        await handin.send(bench, {"data": row})
    await bench.run(100_000)
    assert bench.cycles <= 16_000_000
    print(f"Paced run took {bench.cycles} clocks")
    verify(rows, capture.changes, start)


if __name__ == "__main__":
    assert crc(b"123456789") == 0xF7 and crc([1, 167]) == 0x1E
    short, long = cases()
    seen = runner(short) | runner(long)
    assert len(seen) == 512
    print("Covered all 512 (CRC state, input bit) combinations")
    asyncio.run(paced(short))
    asyncio.run(paced(long))
