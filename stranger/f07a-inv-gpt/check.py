"""Local verification. Run from the repository root with python3 -B stranger/f07a/check.py.

With PYTHONPATH=sw, add --slow to also approximate SPI transaction costs.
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


def crc8(data):
    c = 0
    for b in data:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ (0x31 if c & 128 else 0)) & 255
    return c


def decode_frame(events):
    # A transition's XOR mask 1, 2, 3 corresponds to trit 0, 1, 2.
    level = bits = count = 0
    for i in range(0, len(events) - 1, 2):
        a, b = events[i:i + 2]
        level ^= a ^ b
        if a == b == 3:
            break
        bits = (bits << 3) | (3 * (a - 1) + (b - 1))
        count += 3
    else:
        raise AssertionError("missing aligned end mark")
    assert events[i + 2:] == ([level] if level else []), "bad homing"
    n, pad = divmod(count, 8)
    assert 2 <= n <= 17 and pad <= 2
    assert bits & ((1 << pad) - 1) == 0
    data = (bits >> pad).to_bytes(n, "big")
    assert crc8(data[:-1]) == data[-1], data.hex()
    return list(data[:-1]), level


def verify(changes, start, expected):
    frames = []
    gaps = set()
    before = last = None
    for t, value in changes:
        level = value & 3
        if t <= start:
            before = level
            continue
        if last is None:
            assert before == 0, "capture must start low"
        mask = before ^ level
        if not mask:
            continue
        # The sender must switch both pins of B in the very same sample.
        # A skewed B would give two changes and fail this stricter timing check.
        if last is None or t - last > 200:
            if last is not None:
                assert before == 0
                assert 1000 <= t - last <= 2000, (last, t)
                gaps.add(t - last)
            frames.append([])
        else:
            assert t - last == 75, (last, t)
        frames[-1].append(mask)
        last, before = t, level
    assert before == 0, "capture must end low"
    assert len(frames) == len(expected), (len(frames), len(expected))
    homing = set()
    for events, msg in zip(frames, expected):
        got, home = decode_frame(events)
        assert got == msg, (got, msg)
        homing.add(home)
        if msg == [43]:
            assert ''.join("_PQB"[v] for v in events) == "PQPBBPBPBPPPBBB"
    print(f"{len(frames)} frames, {sum(map(len, frames))} events, "
          f"gaps {sorted(gaps)}, homing masks {sorted(homing)}")


def run_trace(messages):
    with TemporaryDirectory(dir=HERE) as work:
        src, trace = Path(work) / "in.json", Path(work) / "out.txt"
        src.write_text(json.dumps([dict(msg=m, bits=len(m)*8) for m in messages]))
        result = subprocess.run(
            [sys.executable, "-B", "stranger/kit/run_tx.py", "f07a", str(src),
             "--trace", str(trace)], stdout=subprocess.PIPE, text=True)
        assert result.returncode == 0 and "host rule: OK" in result.stdout, result.stdout
        summary = re.search(r"(\d+) clocks, .*setup\(\) returned at clock (\d+)", result.stdout)
        print(f"{summary[1]} clocks, host OK,", end=" ")
        changes = [(int(t), int(v, 16)) for t, v in
                   (line.split() for line in trace.read_text().splitlines())]
        verify(changes, int(summary[2]), messages)


async def run_slow(messages, clocks):
    from pemu.bench import ModelBench
    import handin

    class SlowBench(ModelBench):
        async def write(self, addr, value):
            await self.run(clocks - 1)
            await super().write(addr, value)

        async def read(self, addr, pop=True):
            # Sample early, like an SPI read whose result still needs shifting.
            await self.run(clocks // 3)
            value = await super().read(addr, pop)
            await self.run(clocks - clocks // 3 - 3)
            return value

    bench = SlowBench()
    changes = []

    class Monitor:
        def step(self, wires):
            if not changes or changes[-1][1] != wires:
                changes.append((bench.cycles, wires))

    bench.monitor(Monitor())
    await handin.setup(bench)
    start = bench.cycles
    for msg in messages:
        await handin.send(bench, msg)
    await bench.run(100_000)
    assert bench.cycles <= 16_000_000
    print(f"{clocks} clocks/access, {bench.cycles} clocks,", end=" ")
    verify(changes, start, messages)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--slow", action="store_true")
    args = parser.parse_args()
    assert crc8([43]) == 0x6C and crc8([49, 50, 51]) == 0x66
    rng = random.Random(0xf07a)
    mixed = [[43], [49, 50, 51], [0, 255, 7], [0], [255],
             [0] * 16, [255] * 16, [85, 170] * 8]
    lengths = [[rng.randrange(256) for _ in range(n)] for n in range(1, 17)]
    longest = [[rng.randrange(256) for _ in range(16)] for _ in range(16)]
    for messages in (mixed, lengths, longest, [[i] for i in range(256)]):
        run_trace(messages)
    if args.slow:
        for clocks in (220, 300):
            asyncio.run(run_slow(mixed + lengths + longest, clocks))


if __name__ == "__main__":
    main()
