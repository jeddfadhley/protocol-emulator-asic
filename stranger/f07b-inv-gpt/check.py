"""Additional model tests. Run with PYTHONPATH=sw:stranger/kit from the root."""
import asyncio
import random

from pemu import assemble_file
from pemu.bench import ModelBench
from pemu.model import A_DMA0_ADDR, A_DMA1_ADDR
import rxcommon

import handin
from sender import Signal, generate


async def test(name, s):
    samples = []
    for (t, state), (u, _) in zip(s.events, s.events[1:]):
        assert t < u
        samples.extend([state << 16] * (u - t))
    samples.append(s.events[-1][1] << 16)
    truth = [e["msg"] for e in s.expected]
    w = sum(len(m["data"]) + 5 for m in truth)
    b = ModelBench()
    got, report = await rxcommon.run(b, samples, 3 << 16, handin, len(truth),
                                     4*w + 64, w + 16)
    assert not report["problems"], report
    assert got == truth, (name, got, truth)
    # Inspect firmware diagnostics separately after receive() has returned.
    edge_n = (await b.read(A_DMA0_ADDR) - 544) & 1023
    burst_n = (await b.read(A_DMA1_ADDR) - 288) & 1023
    diagnostics = (await b.ram_read(544, edge_n), await b.ram_read(288, burst_n),
                   await b.ram_read(16, 2))
    print(name, len(truth), "messages, diagnostics", diagnostics, flush=True)
    return diagnostics


async def main():
    for file in ("edges", "bursts", "frame"):
        p = assemble_file(handin._HERE + "/" + file + ".pasm")
        print(p.name, len(p))
        if file == "edges":
            assert p.labels["idle"] == 64 and p.labels["t00"] == 8
    clean = ([], [], [0, 0])
    rng = random.Random(1729)
    s = Signal("min", rng)
    assert await test("no edges", s) == clean
    for tag, gap in enumerate([1, 500, 501, 565, 566, 570, 575, 580, 1164, 1165,
                               1166, 1167, 1168, 1169, 1170, 65536 + 3]):
        s.frame(tag, [], gap=gap)
    assert await test("gap boundaries and timer wrap", s) == clean
    s = Signal("min", rng)
    s.frame(7, [0x5C]*14, intervals=dict(enumerate(range(30, 151), 1)))
    assert set(range(30, 151)) <= {b-a for (a, _), (b, _) in zip(s.events, s.events[1:])}
    assert await test("all legal intervals", s) == clean
    s = Signal("min", rng)
    for tag in range(16):
        s.frame(tag, [])
    assert await test("all empty", s) == clean
    s = Signal("min", rng)
    s.frame(7, [])
    for gap in (151, 152, 170, 200, 498, 499):
        s.frame(7, [], gap=gap, expect=False)
    s.frame(9, [], gap=500)
    edge, _, _ = await test("short gaps", s)
    assert edge.count(482) == 6
    s = Signal("min", rng)
    for d in range(1, 30):
        s.frame(9, [], expect=False, intervals={1:d})
    s.edge(3, 500)
    s.edge(3, 30)
    s.frame(9, [])
    edge, _, _ = await test("short and simultaneous edges", s)
    assert edge == [2] + [12]*28 + [2]
    edge, burst, counts = await test("damaged frames", generate("errors"))
    assert {6, 12, 482} <= set(edge)
    assert {4, 5, 6} <= set(burst)
    assert counts == [3, 1]
    s = Signal("min", rng)
    s.events = [(0, 1)]
    s.edge(1, 1)
    s.frame(3, [])
    s.frame(4, [], expect=False)
    s.events.pop()
    edge, _, _ = await test("non-idle endpoints", s)
    assert edge == [1, 6]


if __name__ == "__main__":
    asyncio.run(main())
