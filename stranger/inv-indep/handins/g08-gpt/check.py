"""Extra model checks. Run with PYTHONPATH=sw:stranger/kit from the root."""

import asyncio
import random

import rxcommon
from run_receive import SlowBench
from pemu.bench import ModelBench

import handin
from sender import EXAMPLE, fields, encode, runs


HIGH = 1 << 16


def wave(halves, gap=1956):
    return [v * HIGH for v in halves for _ in range(100)] + [0] * gap


async def check(name, samples, messages, *, bad=False, slow=False):
    bench = SlowBench(220) if slow else ModelBench()
    n = len(messages)
    result, report = await rxcommon.run(bench, samples, HIGH, handin, n,
                                        28 * n + 64, 7 * n + 16)
    assert not report["problems"], (name, report)
    flags = await bench.flags()
    rejected = bool(flags & handin.ERROR or not flags & handin.IDLE)
    assert rejected == bad, (name, flags, result)
    assert result == ([] if bad else messages), (name, messages, result)
    print("OK", name, flush=True)


async def main():
    msg = [EXAMPLE]
    halves = encode(fields(EXAMPLE))
    good = wave(map(int, halves))
    await check("idle", [0] * 500, [])
    await check("initial high", good, msg, bad=True)
    for pad in (False, True):
        await check(f"minimum gap, slow={pad}", [0]+good, msg, slow=pad)
        await check(f"short final gap, slow={pad}", [0]+good[:-1], msg,
                    bad=True, slow=pad)
    await check("short internal gap", [0]+good[:-1]+good, msg*2, bad=True)
    await check("long idle intervals", [0]*65537+good+[0]*66500+good, msg*2)
    await check("activity after frame", [0]+good+[HIGH, 0], msg, bad=True)
    await check("incomplete frame", [0]+good[:1400]+[0]*3000, msg, bad=True)
    # The double high after this shortened preamble low would span a midpoint.
    await check("bad pair", [0]+good[:300]+[0]*100+good[500:], msg, bad=True)
    for offset, length, limits in [(0, 300, (289, 311)), (300, 200, (191, 209)),
                                   (700, 100, (93, 107)), (4300, 100, (93, 107))]:
        for width in limits:
            altered = good[:offset]+[good[offset]]*width+good[offset+length:]
            await check(f"run {offset} width {width}", [0]+altered, msg, bad=True)
    for offset in (1, 70, 71, 98, 301, 510, 4402):
        changed = good.copy()
        changed[offset] ^= HIGH
        await check(f"glitch at {offset}", [0]+changed, msg, bad=True)
    for name, malformed in [
        ("odd parity", halves[:-4]+halves[-4:-2][::-1]+halves[-2:]),
        ("stop zero", halves[:-2]+"10"),
        ("extra bit", halves+"01"),
        ("missing anchor", encode(fields(EXAMPLE)[:-4])),
        ("underflow", encode("00"*5+"0000")),
        ("overflow", encode("10"*5+"1111")),
        ("bad even stretch", encode("11"+"10"*4+"1100"+"0011")),
        ("cut at distance one", encode("11"+"01"*4+"0100"+"0101")),
        ("cut at distance zero", encode("11"+"01"*4+"0100"+"0100")),
        ("cut at distance minus one", encode("11"+"01"*4+"0100"+"0011")),
    ]:
        await check(name, [0]+good+wave(map(int, malformed))+good, msg*3, bad=True)

    # Exercise each possible cut placement. Use both ascending and
    # descending changes and keep cuts at least two units wide.
    rng = random.Random(3936)
    for first in (0, 16):
        expected = []
        samples = [0]
        for mask in range(first, first+16):
            values = [rng.randrange(16)]
            for i in range(5):
                choices = [v for v in range(16)
                           if (abs(v-values[-1]) >= 2) == bool(mask & (1 << i))]
                values.append(rng.choice(choices))
            expected.append(values)
            for level, width in runs(encode(fields(values)), "local", rng):
                samples.extend([level * HIGH] * width)
            samples.extend([0] * 1956)
        await check(f"cut masks {first} through {first+15}", samples, expected)


if __name__ == "__main__":
    asyncio.run(main())
