"""From the repository root, run with PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=sw python3 stranger/squish-tx/check.py."""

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


HERE = Path(__file__).resolve().parent


def check_trace(changes, start, end, expected):
    """Use only the judged part of DATA. Require exact nominal timing."""
    frames = []
    level = None
    for clock, pins in changes:
        new = pins & 1
        if clock <= start:
            level = new
            continue
        if new != level:
            assert clock < end
            if not frames:
                assert level == 0  # DATA was already driven low at setup return.
            if not frames or clock - frames[-1][-1] >= 250:
                frames.append([])
            frames[-1].append(clock)
            level = new
    assert len(frames) == len(expected)
    assert end - frames[-1][-1] >= 250
    assert end <= 16_000_000
    assert [t - frames[0][0] for t in frames[0]] == [
        0, 60, 125, 195, 270, 350, 410, 465, 515, 560, 600, 660
    ]  # TASK.md example [240]
    for flips, msg in zip(frames, expected):
        previous = None
        bits = []
        for a, b in zip(flips, flips[1:]):
            n, remainder = divmod(b - a, 5)
            assert remainder == 0 and 8 <= n <= 16, (a, b)
            if previous in (None, 8, 16):
                assert n == 12
            else:
                assert abs(n - previous) == 1
                bits.append("1" if n > previous else "0")
            previous = n
        assert previous not in (None, 8, 16)
        assert 8 <= len(bits) <= 128 and len(bits) % 8 == 0
        decoded = [int("".join(bits[i:i+8]), 2) for i in range(0, len(bits), 8)]
        assert decoded == msg, (flips[0], decoded, msg)
    print(f"{len(frames)} messages, {sum(len(f)-1 for f in frames)} exact symbols, "
          f"{end} clocks, minimum gap {min(b[0]-a[-1] for a,b in zip(frames, frames[1:]))}")


def run_kit(messages):
    with TemporaryDirectory(dir=HERE) as folder:
        inputs = Path(folder) / "messages.json"
        trace = Path(folder) / "trace.txt"
        inputs.write_text(json.dumps([dict(msg=m, bits=len(m)*8) for m in messages]))
        output = subprocess.check_output([
            sys.executable, "stranger/kit/pio_check.py", "stranger/kit/run_tx.py",
            "squish-tx", str(inputs), "--trace", str(trace)
        ], text=True)
        print("\n".join(line for line in output.splitlines()
                        if not line.startswith(("send #", "trace:"))))
        assert "host rule: OK" in output and "PLAIN-PIO RULE: OK" in output
        end, start = re.search(r"(\d+) clocks, .*returned at clock (\d+)", output).groups()
        changes = [(int(t), int(v, 16)) for t, v in
                   (line.split() for line in trace.read_text().splitlines())]
        check_trace(changes, int(start), int(end), messages)


class SlowBench(ModelBench):
    """Approximate SPI traffic by charging 220 clocks per host access."""

    async def write(self, addr, value):
        await self.run(219)
        await super().write(addr, value)

    async def read(self, addr, pop=True):
        result = await super().read(addr, pop)
        await self.run(217)
        return result


class Recorder:
    def __init__(self):
        self.changes = []
        self.clock = 0

    def step(self, wires):
        if not self.changes or self.changes[-1][1] != wires:
            self.changes.append((self.clock, wires))
        self.clock += 1


async def run_slow(messages):
    bench = SlowBench()
    trace = bench.monitor(Recorder())
    await handin.setup(bench)
    start = bench.cycles
    for msg in messages:
        await handin.send(bench, msg)
    await bench.run(100_000)
    print("Model with 220-clock accesses")
    check_trace(trace.changes, start, bench.cycles, messages)


if __name__ == "__main__":
    rng = random.Random(12345)
    examples = [[240], [180], [176, 0, 255], [7]]
    sizes = [[rng.randrange(256) for _ in range(n)] for n in range(1, 17)]
    # Start 000 to reach 9, then alternate between 10 and 9 without snaps.
    long_frames = [[0x15] + [0x55]*15, [0]*16, [255]*16, [240]*16,
                   list(range(16)), [0x55]*16, [0xaa]*16, [0x0f]*16]
    run_kit(examples + [[v] for v in range(256)] + sizes + long_frames)
    asyncio.run(run_slow(examples + sizes + long_frames))
