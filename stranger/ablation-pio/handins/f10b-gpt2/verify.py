"""Local checks from TASK.md. Run from repo root with PYTHONPATH=sw."""
import argparse
import asyncio
from itertools import permutations
import json
import os
import random
import re
import subprocess
import sys

from pemu.bench import ModelBench

import handin


HERE = os.path.dirname(os.path.abspath(__file__))
ORDERS = list(permutations(range(4)))


def cases():
    rng = random.Random(10)
    out = [{"tag": 5, "data": [200]}, {"tag": 0, "data": []}]
    out += [{"tag": 255, "data": [255] * 15},
            {"tag": 0, "data": [0] * 15},
            {"tag": 244, "data": []}, {"tag": 243, "data": []},
            {"tag": 250, "data": []}, {"tag": 255, "data": []}]
    out.append({"tag": 0, "data": [17*i for i in range(1, 16)]})
    for length in range(2, 16):
        out.append({"tag": rng.randrange(256),
                    "data": [rng.randrange(256) for _ in range(length)]})
    return out


def decode(changes, start, end, messages):
    # Ignore the scratch pins, including changes where all Qs stayed put.
    prev = None
    frames = []
    gaps = []
    for t, v in changes:
        q = v & 15
        if t <= start:
            prev = q
            continue
        if not frames:
            assert prev == 15, ("E1", prev)
        mask = prev ^ q
        prev = q
        if not mask:
            continue
        assert mask in (1, 2, 4, 8), ("E2", t, mask)
        if frames:
            dt = t - frames[-1][-1][0]
            if dt >= 400:
                gaps.append(dt)
                frames.append([])
            else:
                expected = 40 if len(frames[-1]) % 4 else 100
                assert dt == expected, ("E3 or non-nominal", t, dt, expected)
        else:
            frames.append([])
        frames[-1].append((t, mask.bit_length()-1))
    assert prev == 15
    assert not frames or end - frames[-1][-1][0] >= 400, "E4"
    got = []
    covered = [set(), set()]
    for edges in frames:
        assert len(edges) % 4 == 0, "E5"
        orders = [tuple(k for t, k in edges[i:i+4]) for i in range(0, len(edges), 4)]
        assert all(p in ORDERS for p in orders), "E6"
        groups = [ORDERS.index(p) for p in orders]
        assert 6 <= len(groups) <= 36 and len(groups) % 2 == 0, "E7"
        assert groups[0] == 23 and groups[-1] == 18 and max(groups[1:-1]) < 16, "E8"
        for p in range(2):
            covered[p].update(groups[p+1:-1:2])
        bs = [16*h+l for h, l in zip(groups[1:-1:2], groups[2:-1:2])]
        check = (7 + sum(i*b for i, b in enumerate(bs[:-1], 1))) % 251
        assert bs[-1] == check, ("E9", bs, check)
        got.append({"tag": bs[0], "data": bs[1:-1]})
    assert got == messages, (got, messages)
    print(len(got), "frames,", sum(map(len, frames)), "edges, exact 40/100 spacing,",
          "distinct high/low nibbles", list(map(len, covered)),
          "gap range", (min(gaps), max(gaps)) if gaps else None)


def runner(messages):
    path = os.path.join(HERE, "test.json")
    trace = os.path.join(HERE, "test.txt")
    with open(path, "w") as f:
        json.dump([{"msg": m, "bits": 8*(1 + len(m["data"]))} for m in messages], f)
    report = subprocess.check_output(
        [sys.executable, "stranger/kit/pio_check.py", "stranger/kit/run_tx.py",
         "f10b", path, "--trace", trace], text=True)
    print(report)
    end = int(re.search(r"(\d+) clocks,", report)[1])
    start = int(re.search(r"returned at clock (\d+)", report)[1])
    with open(trace) as f:
        decode([(int(t), int(v, 16)) for t, v in map(str.split, f)], start, end, messages)


class SlowBench(ModelBench):
    """Approximate SPI access times. All computation is still on the model."""
    def __init__(self, clocks):
        super().__init__()
        self.access = clocks
        self.changes = []
        self.monitor(self)

    def step(self, wires):
        if not self.changes or wires != self.changes[-1][1]:
            self.changes.append((self.cycles, wires))

    async def write(self, addr, value):
        await self.run(self.access-1)
        await super().write(addr, value)

    async def read(self, addr, pop=True):
        await self.run(self.access-3)
        return await super().read(addr, pop)


async def slow(messages, clocks):
    b = SlowBench(clocks)
    await handin.setup(b)
    start = b.cycles
    for m in messages:
        await handin.send(b, m)
    await b.run(100000)
    assert b.cycles <= 16000000
    print(clocks, "clocks/access,", b.cycles, "clocks total")
    decode(b.changes, start, b.cycles, messages)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--slow", type=int)
    suite = parser.add_mutually_exclusive_group()
    suite.add_argument("--stress", action="store_true")
    suite.add_argument("--all-bytes", action="store_true")
    suite.add_argument("--empty", action="store_true")
    args = parser.parse_args()
    messages = cases()
    if args.stress:
        messages = [messages[i] for i in (2, 3, 8, -1)] * 4
    elif args.all_bytes:
        messages = [{"tag": i, "data": list(range(i+1, i+16))}
                    for i in range(0, 256, 16)]
    elif args.empty:
        messages = []
    if args.slow:
        asyncio.run(slow(messages, args.slow))
    else:
        runner(messages)
