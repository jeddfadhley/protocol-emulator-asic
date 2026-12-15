"""Extra model tests, including a host slowed to 220 clocks per access."""

import asyncio
import json
import random
from pathlib import Path

from pemu.bench import ModelBench

import handin
from check import decode


class SlowBench(ModelBench):
    async def write(self, addr, value):
        await self.run(219)
        await super().write(addr, value)

    async def read(self, addr, pop=True):
        await self.run(80)
        result = await super().read(addr, pop)
        await self.run(137)
        return result


class Line:
    def __init__(self):
        self.samples = bytearray()

    def step(self, wires):
        self.samples.append(wires & 1)


async def test(bench, messages):
    await handin.setup(bench)
    line = bench.monitor(Line())
    for msg in messages:
        await handin.send(bench, msg)
    await bench.run(100_000)
    actual, gaps, checks = decode(line.samples)
    assert actual == messages
    assert not ((await bench.status(0)) & 0x7000), "sticky engine error"
    print(type(bench).__name__, len(messages), "frames OK, minimum gap",
          min(gaps), "distinct check bytes", len(set(checks)))
    return checks


def cover_checks():
    # Select a reproducible set of raw messages with all possible check bytes.
    rng = random.Random(0xF12A)
    by_check = {}
    while len(by_check) < 256:
        msg = [rng.randrange(65536) for _ in range(rng.randint(1, 4))]
        s = len(msg)
        for v in msg:
            for shift in range(14, -1, -2):
                s = (5 * s + ((v >> shift) & 3) + 1) % 256
        by_check.setdefault(s, msg)
    return list(by_check.values())


if __name__ == "__main__":
    cases = json.loads(Path(__file__).with_name("cases.json").read_text())
    asyncio.run(test(SlowBench(), [item["msg"] for item in cases]))
    checks = asyncio.run(test(ModelBench(), cover_checks()))
    assert set(checks) == set(range(256))
