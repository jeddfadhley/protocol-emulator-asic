"""Additional model tests. Run with PYTHONPATH=sw:stranger/kit from the root."""
import asyncio
import random

import handin
import rxcommon
from run_receive import ModelBench, SlowBench
from test_signal import capture, changes


def samples(events, tail):
    result = []
    prev = 0
    for t, value in changes(events, tail):
        assert t >= len(result)
        result.extend([prev] * (t - len(result)))
        prev = value
    return result


async def check(name, wire, msgs, valid=True, pad=0):
    bench = SlowBench(pad) if pad else ModelBench()
    w = sum(5 + 2 * len(m["words"]) for m in msgs)
    got, report = await rxcommon.run(bench, wire, 3 << 16, handin,
                                     len(msgs), 4*w + 64, w + 16)
    assert not report["problems"], (name, report)
    assert got == (msgs if valid else []), (name, got)
    assert bool(await bench.flags() & handin.ERROR) != valid, name


async def main():
    rng = random.Random(505)
    await check("idle", [0] * 1200, [])
    msgs = [{"ch": 5, "words": []}]
    edges = capture(msgs, "min", rng)
    good = samples(edges, 500)
    await check("boundaries", good, msgs)

    cases = {"early start": good[1:], "short tail": good[:-1],
             "high start": [1 << 16] + good[1:],
             "short header": samples(edges[:5], 500),
             "missing close": samples(edges[:-1], 500),
             "excess bit": samples(edges + [(1140, 1)], 500)}
    for i in range(6, 16):
        bad = edges.copy()
        t, mask = bad[i]
        bad[i] = t, mask ^ 3
        if i < 14:  # fix parity to isolate CRC
            t, mask = bad[14]
            bad[14] = t, mask ^ 3
        cases[f"bit {i}"] = samples(bad, 500)
    for i in (1, 4, 6, 9, 14, 15):
        for dt in (39, 61):
            bad = edges[:i] + [(t + dt - 40, mask) for t, mask in edges[i:]]
            cases[f"interval {i} at {dt}"] = samples(bad, 500)
    for i in (0, 1, 14, 15):
        bad = edges.copy()
        bad[i] = edges[i][0], 3
        cases[f"both rails {i}"] = samples(bad, 500)
    for offset in range(1, 40):
        # One-sample pulses, including while the raw edge detector is busy.
        bad = good.copy()
        bad[500 + offset] ^= 2 << 16
        cases[f"glitch +{offset}"] = bad
    for name, wire in cases.items():
        await check(name, wire, msgs, False)
    print("Rejected", len(cases), "single-frame errors")

    two = capture(msgs * 2, "min", rng)
    for dt in (40, 60, 61, 499, 500, 501, 65536 + 39):
        moved = two[:16] + [(t + dt - 500, m) for t, m in two[16:]]
        await check(f"gap {dt}", samples(moved, 500), msgs * 2, dt >= 500)
    print("Gap thresholds and long idle OK")

    for group in range(4):
        block = []
        for h in range(group*16, group*16 + 16):
            block.append(dict(ch=h >> 3, words=[rng.getrandbits(16) for _ in range(h & 7)]))
        events = capture(block, "sweep", rng)
        await check(f"headers {group}", samples(events, 500), block)
    print("All 64 headers OK")
    await check("slow boundaries", good, msgs, pad=220)
    await check("slow cutoff", good[:-1], msgs, False, pad=220)
    print("Slow host cutoff OK")


if __name__ == "__main__":
    asyncio.run(main())
