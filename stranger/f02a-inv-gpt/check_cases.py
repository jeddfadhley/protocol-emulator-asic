"""Extra model checks. Run with PYTHONPATH=sw:stranger/kit from the repository root."""

import asyncio
from random import Random

from pemu.bench import ModelBench
import rxcommon

import handin
import sender


def signal(pulses):
    samples = [0] * (sum(pulses[-1]) + 1)
    for t, width in pulses:
        samples[t:t+width] = [1 << 16] * width
    return samples


def codes(*values):
    positions = [0] + [p for c in values for p in divmod(c, 6)]
    return list(sender.pulses(positions, 1, Random(0), "nominal"))


def move(pulses, i, dt):
    return pulses[:i] + [(t + dt, w) for t, w in pulses[i:]]


def cases():
    yield "idle", [0] * 300, []
    example = codes(7, 20, 15, 35)
    assert [t - 1 for t, w in example] == [0, 700, 1300, 2100, 2600, 3200, 3900, 4700, 5300]
    yield "example", signal(example), [[7, 20]]
    yield "first high", signal(example)[1:], None
    yield "last high", signal(example)[:-1], None
    yield "no END", signal(example[:-2]), None
    yield "only LEAD", signal(example[:1]), None
    for w in [1, 32, 33, 47, 48]:
        p = example[:]
        p[2] = (p[2][0], w)
        yield f"width {w}", signal(p), [[7, 20]] if 33 <= w <= 47 else None
    for c in [32, 33, 34]:
        yield f"reserved {c}", signal(codes(7, 23, c, 35)), None
    yield "wrong CHECK", signal(codes(7, 20, 14, 35)), None
    yield "no payload", signal(codes(31, 35)), None
    yield "immediate END", signal(codes(35)), None
    yield "too long", signal(codes(*([0]*26), sender.check([0]*26), 35)), None
    yield "negative position", signal(move(example, 1, -200)), None
    yield "position six", signal(move(example, 2, 500)), None
    for gap in [2996, 2997, 2998, 2999, 3000, 65536 + 1]:
        second = move(example, 0, example[-1][0] + gap - example[0][0])
        yield f"gap {gap}", signal(example + second), [[7, 20]]*2 if gap >= 3000 else None
    for k in range(1, 12):
        # Use a transition between payload pairs so any k can occur.
        a, b = max(0, 6-k), max(0, k-6)
        msg = [a, 6*b]
        pulses = codes(*msg, sender.check(msg), 35)
        assert pulses[3][0] - pulses[2][0] == 100*k
        for sign in [-1, 1]:
            for outside in [0, 1]:
                dt = sign*(4*k + 6 + outside)
                yield f"k={k} dt={dt}", signal(move(pulses, 3, dt)), None if outside else [msg]


async def main():
    total = 0
    for name, samples, expected in cases():
        bench = ModelBench()
        got, rep = await rxcommon.run(bench, samples, 1 << 16, handin,
                                      len(expected or []), 64, 16)
        assert not rep["problems"], (name, rep)
        if expected is None:
            assert got == [{"error": "invalid HEXPAIR capture"}], (name, got)
        else:
            assert got == expected, (name, got, expected)
        total += 1
    print(total, "model checks passed")


if __name__ == "__main__":
    asyncio.run(main())
