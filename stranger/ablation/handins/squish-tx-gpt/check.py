"""Local waveform tests. From the repository root run
PYTHONPATH=sw python3 -B stranger/squish-tx/check.py
"""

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


def check(changes, start, end, messages):
    # The runner includes setup. Keep the level at sample zero of the
    # judged capture, then count only changes to bit 0 after that sample.
    frames = []
    level = None
    for clock, value in changes:
        data = value & 1
        if clock > start and data != level:
            if not frames or clock - frames[-1][-1] >= 250:
                frames.append([])
            frames[-1].append(clock)
        level = data

    assert end <= 16_000_000
    assert len(frames) == len(messages), len(frames)
    if frames:
        assert end - frames[-1][-1] >= 250

    symbols = 0
    for k, flips in enumerate(frames):
        bits = ""
        prev = None
        for a, b in zip(flips, flips[1:]):
            d = b - a
            n = (d + 2) // 5
            assert 8 <= n <= 16 and abs(d - 5*n) <= 1, (k, a, d)
            assert d == 5*n, ("off nominal", k, a, d)
            if prev is None or prev in (8, 16):
                assert n == 12, (k, a, prev, n)
            else:
                assert abs(n - prev) == 1, (k, a, prev, n)
                bits += "1" if n > prev else "0"
            prev = n
            symbols += 1
        assert prev not in (None, 8, 16), (k, prev)
        assert 8 <= len(bits) <= 128 and len(bits) % 8 == 0
        decoded = [int(bits[i:i+8], 2) for i in range(0, len(bits), 8)]
        assert decoded == messages[k], (k, decoded, messages[k])

    gaps = [b[0] - a[-1] for a, b in zip(frames, frames[1:])]
    print(f"{len(frames)} messages, {symbols} exact symbols, "
          f"minimum gap {min(gaps, default=None)}, {end} clocks")


def run_kit(messages):
    with TemporaryDirectory(dir=Path(__file__).resolve().parent) as folder:
        source = Path(folder) / "messages.json"
        trace = Path(folder) / "trace.txt"
        source.write_text(json.dumps([{"msg": m, "bits": 8*len(m)} for m in messages]))
        log = subprocess.check_output([
            sys.executable, "-B", "stranger/kit/ablation_check.py",
            "stranger/kit/run_tx.py", "squish-tx", str(source), "--trace", str(trace)
        ], text=True)
        assert "host rule: OK" in log and "ABLATION RULE: OK" in log, log
        end = int(re.search(r"(\d+) clocks,", log)[1])
        start = int(re.search(r"setup\(\) returned at clock (\d+)", log)[1])
        changes = [(int(t), int(v, 16)) for t, v in
                   (line.split() for line in trace.read_text().splitlines())]
        print("Kit, host and ablation OK,", end=" ")
        check(changes, start, end, messages)


class SlowBench(ModelBench):
    """Approximate SPI throughput by spacing model accesses 220 clocks apart."""
    async def write(self, addr, value):
        await self.run(219)
        await super().write(addr, value)

    async def read(self, addr, pop=True):
        await self.run(217)
        return await super().read(addr, pop)


async def run_slow(messages):
    bench = SlowBench()
    changes = []

    class Recorder:
        def step(self, wires):
            if not changes or wires != changes[-1][1]:
                changes.append((bench.cycles, wires))

    bench.monitor(Recorder())
    await handin.setup(bench)
    start = bench.cycles
    for msg in messages:
        await handin.send(bench, msg)
    await bench.run(100_000)
    print("Slow model,", end=" ")
    check(changes, start, bench.cycles, messages)


if __name__ == "__main__":
    rng = random.Random(20261221)
    lengths = [[rng.randrange(256) for _ in range(n)] for n in range(1, 17)]
    longest = [[v]*16 for v in (0, 255, 240, 15, 85, 170)]
    longest += [[0x15] + [0x55]*15, [0xea] + [0xaa]*15]
    longest += [[rng.randrange(256) for _ in range(16)] for _ in range(8)]
    run_kit([[v] for v in range(256)])
    run_kit(lengths)
    run_kit(longest)
    asyncio.run(run_slow(longest))
