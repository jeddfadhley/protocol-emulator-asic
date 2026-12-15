"""From the repository root, run python3 -B stranger/f02b/check.py."""

import json
from pathlib import Path
import random
import re
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent


def checksum(words):
    c = 0x5A3
    for x in [len(words) - 1, *words]:
        c = (((c << 5) | (c >> 7)) & 0xFFF) ^ x
    return c


def verify(changes, start, clocks, messages):
    """Consume all edges of the two judged wires, including the tail."""
    assert clocks <= 16_000_000
    level = None
    edges = []
    for t, pins in changes:
        assert t < clocks
        pins &= 3
        if t <= start:
            level = pins
        elif pins != level:
            if not edges:
                assert level == 0
            edges.append((t, pins))
            level = pins
    assert level == 0
    it = iter(edges)
    gaps = []
    decoded = []
    slots = 0
    end = None
    for t, stb in it:
        assert stb == 1, ("expected frame start", t)
        if end is not None:
            gaps.append(t - end)
            assert t - end >= 2000
        digits = []
        while not digits or len(digits) < 4 * (digits[0] + 1) + 5:
            r, high = next(it)
            f, low = next(it)
            boundary, new_stb = next(it)
            assert (high, low, new_stb) == (stb | 2, stb, stb ^ 1), t
            length = boundary - t
            assert t < r < f < boundary and 31 <= f - r <= 49
            assert 530 <= length <= 670
            d = r - t
            matches = [k for k in range(8)
                       if 4 * abs(10 * d - (k + 1) * length) <= length]
            assert len(matches) == 1, (t, d, length)
            k = matches[0]
            # Stronger than required. Check for exact nominal timing too.
            assert (length, d, f - r) == (600, 60 * (k + 1), 40), t
            digits.append(k)
            t, stb = boundary, new_stb
        assert stb == 0
        end = t
        slots += len(digits)
        words = [int("".join(map(str, digits[i:i + 4])), 8)
                 for i in range(1, len(digits), 4)]
        check = words.pop()
        assert check == checksum(words), (words, check)
        decoded.append(words)
    assert decoded == messages, decoded
    print(f"{len(decoded)} frames, {slots} nominal slots, gaps {sorted(set(gaps))}, "
          f"{clocks} clocks", flush=True)


def run(messages):
    with tempfile.TemporaryDirectory(dir=HERE) as directory:
        src = Path(directory) / "messages.json"
        trace = Path(directory) / "trace.txt"
        src.write_text(json.dumps([dict(msg=m, bits=12 * len(m)) for m in messages]))
        log = subprocess.check_output(
            [sys.executable, "-B", "stranger/kit/run_tx.py", "f02b", src, "--trace", trace],
            text=True)
        assert "host rule: OK" in log
        clocks = int(re.search(r"(\d+) clocks,", log)[1])
        start = int(re.search(r"returned at clock (\d+)", log)[1])
        changes = [(int(t), int(pins, 16)) for t, pins in
                   (line.split() for line in trace.read_text().splitlines())]
        verify(changes, start, clocks, messages)


def cases():
    rng = random.Random(0xF02B)
    example = [100, 4000]
    assert checksum(example) == 0o5072
    mixed = [example, [0], [4095], [0] * 8, [4095] * 8,
             [0o0123, 0o4567, 0o7654, 0o3210], [checksum([0])],
             [checksum([0]) ^ 4095]]
    mixed += [[rng.randrange(4096) for _ in range(n)] for n in range(1, 9)]
    # Each digit in every payload position, then force every CHECK digit
    # in every position by choosing the last word of a random prefix.
    longest = [[k * 0o1111] * 8 for k in range(8)]
    for k in range(8):
        m = [rng.randrange(4096) for _ in range(7)] + [0]
        m[-1] = checksum(m) ^ (k * 0o1111)
        longest.append(m)
    return mixed, longest


async def slow_host(messages):
    """Approximate SPI latency by padding each model access to 220 clocks."""
    from pemu.bench import ModelBench
    import handin

    class SlowBench(ModelBench):
        async def read(self, addr, pop=True):
            await self.run(217)
            return await super().read(addr, pop)

        async def write(self, addr, value):
            await self.run(219)
            await super().write(addr, value)

    class Monitor:
        def __init__(self):
            self.changes = []

        def step(self, wires):
            if not self.changes or wires != self.changes[-1][1]:
                self.changes.append((bench.cycles, wires))

    bench = SlowBench()
    recorder = bench.monitor(Monitor())
    await handin.setup(bench)
    start = bench.cycles
    assert bench.core.pin_oe & 3 == 3
    for msg in messages:
        await handin.send(bench, msg)
        assert (await bench.status(0)) & 0x7000 == 0
    await bench.run(100_000)
    verify(recorder.changes, start, bench.cycles, messages)


if __name__ == "__main__":
    if sys.argv[1:] == ["--slow"]:
        import asyncio
        asyncio.run(slow_host(cases()[0]))
    else:
        for batch in cases():
            run(batch)
