"""Offline tests. From repository root run PYTHONPATH=sw python3 -B stranger/f04b/check.py."""

import asyncio
import importlib.util
import json
from pathlib import Path
import random
import re
import subprocess
import sys
import tempfile

from pemu.bench import ModelBench


HERE = Path(__file__).resolve().parent
EXAMPLE = {"addr": 5, "data": [128]}
EXAMPLE_STATES = """
01 00 10 11 | 01 11 10 00 10 11 10 11 10 | 00 01 00 01 11 10 11 10 00 10
| 00 10 00 01 11 01 00 01 11 | 10 00 01 11
""".replace("|", "").split()


def decode(steps):
    assert steps.startswith("FFFF")
    close = re.search("R{4,}", steps[4:])
    assert close and steps[4 + close.end():] in ("", "F", "FF", "FFF")
    body = steps[4:4 + close.end() - 4]
    bits = []
    zeros = 0
    for step in body:
        if zeros == 3:
            assert step == "F"
            zeros = 0
            continue
        bits.append(int(step == "F"))
        zeros = zeros + 1 if step == "R" else 0
    assert zeros != 3 and len(bits) >= 16 and len(bits) % 8 == 0
    frame = [sum(bits[i + j] << j for j in range(8)) for i in range(0, len(bits), 8)]
    assert frame[0] & 15 == len(frame) - 2
    c = 0
    for b in frame[:-1]:
        c = (((c << 1) | (c >> 7)) + b) & 255
    assert frame[-1] == c
    return {"addr": frame[0] >> 4, "data": frame[1:-1]}, len(steps) - 4 - close.end(), zeros


def verify(changes, start, end, messages):
    assert end <= 16_000_000 and changes[0][0] == 0
    frames = []
    gaps = []
    prev = None
    last_edge = None
    for t, value in changes:
        pins = value & 3
        if t <= start:
            prev = pins
            continue
        if pins == prev:
            continue
        changed = pins ^ prev
        assert changed in (1, 2), (t, changed)
        if last_edge is None or t - last_edge >= 500:
            assert prev == 3
            gaps.append(t - (start if last_edge is None else last_edge))
            frames.append([])
        else:
            assert t - last_edge == 50, (last_edge, t)
        forward = (changed == 1) == (prev in (0, 3))
        frames[-1].append(("F" if forward else "R", f"{pins & 1}{pins >> 1}"))
        prev = pins
        last_edge = t
    assert prev == 3
    gaps.append(end - (start if last_edge is None else last_edge) - 1)
    assert min(gaps) >= 1500
    assert len(frames) == len(messages)
    parks, tails = set(), set()
    for i, (frame, expected) in enumerate(zip(frames, messages)):
        steps, states = zip(*frame)
        actual, park, tail = decode("".join(steps))
        assert actual == expected, (i, actual, expected)
        if expected == EXAMPLE:
            assert list(states) == EXAMPLE_STATES
        parks.add(park)
        tails.add(tail)
    print(f"{len(messages)} messages, {sum(map(len, frames))} edges, "
          f"shortest idle {min(gaps)} clocks, parking {sorted(parks)}, "
          f"body trailing zeros {sorted(tails)}", flush=True)


def runner(messages):
    items = [{"msg": m, "bits": 4 + 8 * len(m["data"])} for m in messages]
    with tempfile.TemporaryDirectory(dir=HERE) as scratch:
        src, trace = Path(scratch, "msgs.json"), Path(scratch, "trace.txt")
        src.write_text(json.dumps(items))
        log = subprocess.check_output(
            [sys.executable, "-B", "stranger/kit/ablation_check.py",
             "stranger/kit/run_tx.py", "f04b", str(src), "--trace", str(trace)],
            text=True)
        assert "host rule: OK" in log and "ABLATION RULE: OK" in log
        end, start = map(int, re.search(r"(\d+) clocks, .*?returned at clock (\d+)", log).groups())
        print(log[log.index(f"{end} clocks"):].strip(), flush=True)
        changes = [(int(t), int(v, 16)) for t, v in
                   (line.split() for line in trace.read_text().splitlines())]
        verify(changes, start, end, messages)


class SlowBench(ModelBench):
    """Approximate slow SPI using only public bench operations."""

    async def write(self, addr, value):
        await self.run(219)
        await super().write(addr, value)

    async def read(self, addr, pop=True):
        result = await super().read(addr, pop)
        await self.run(217)
        return result


class Trace:
    def __init__(self):
        self.changes = []
        self.clock = 0

    def step(self, wires):
        if not self.changes or wires != self.changes[-1][1]:
            self.changes.append((self.clock, wires))
        self.clock += 1


async def slow_test(messages):
    spec = importlib.util.spec_from_file_location("handin", HERE / "handin.py")
    handin = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(handin)
    bench = SlowBench()
    trace = bench.monitor(Trace())
    await handin.setup(bench)
    start = bench.cycles
    for msg in messages:
        await handin.send(bench, msg)
    await bench.run(100_000)
    print(f"220 clocks per access, {bench.cycles} clocks")
    verify(trace.changes, start, bench.cycles, messages)


if __name__ == "__main__":
    rng = random.Random(0xF04B)
    cases = [EXAMPLE, {"addr": 0, "data": []}, {"addr": 0, "data": [2]},
             {"addr": 15, "data": []}]
    for b in (255, 0, 85, 170):
        cases.extend([{"addr": 15, "data": [b] * 15}] * 3)
    runner(cases)
    asyncio.run(slow_test(cases))
    runner([{"addr": a, "data": [rng.randrange(256) for _ in range(n)]}
            for a in range(16) for n in range(16)])
    runner([])
