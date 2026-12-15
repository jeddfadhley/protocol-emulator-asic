"""Local firmware test. From the repository root, run
PYTHONPATH=sw python3 -B stranger/ir_rc5/sweep.py

Exercise the model's engine once per tick. Shorten the idle gaps, present
synchronized inputs and collect pushes directly. Use run_receive.py separately
to cover the synchronizer, divider, DMA, host and protocol-length gaps.
"""

import asyncio
import random

from pemu.bench import ModelBench
from pemu.model import Effects

import handin
import sender


def cases(tick):
    # Test every tick phase at both limits of the rearm window.
    for phase in range(tick):
        # A0 ends 6 periods late, C5 ends 5 early (1,325 us apart).
        yield 0, 80_000, [6, -5] * 7, phase
        # Fourteen ones, with the latest possible boundary transitions.
        yield 0x1FBF, 97_800, [6] * 14, phase

    rng = random.Random(3010)
    payloads = list(range(8192))
    rng.shuffle(payloads)
    corners = [(80_000, -5), (80_000, 6), (97_800, -5), (97_800, 6)]
    for i, expected in enumerate(payloads):
        if i % 5 == 4:
            period = rng.randint(80_000, 97_800)
            offsets = [rng.uniform(-5, 6) for _ in range(14)]
        else:
            period, offset = corners[i % 5]
            offsets = [offset] * 14
        yield expected, period, offsets, i % tick


async def main():
    bench = ModelBench()
    await handin.setup(bench)
    await bench.run(1)  # restart
    engine = bench.core.engines[0]
    program = bench.core.imem[0]
    tick = engine.clkdiv + 1
    count = 0
    for expected, period, offsets, phase in cases(tick):
        msg = dict(address=(expected >> 7) & 31, command=expected & 127,
                   toggle=expected >> 12)
        start = 10_000 + phase
        changes = iter(sender.edges(start, period, msg, iter(offsets)))
        end = start + 14 * period + 100_000
        change = next(changes)
        level = sender.IDLE
        words = []
        for clock in range(0, end, tick):
            if clock >= change[0]:
                _, level = change
                change = next(changes, (end, sender.IDLE))
            fx = Effects()
            engine.execute(level >> 8, 0, program, fx)
            assert not (fx.oe_mask or fx.out_mask)
            if fx.rx_push is not None:
                words.append(fx.rx_push)
        assert words == [expected], (msg, period, offsets, start, words)
        assert engine.pc == 0 and engine.armed
        count += 1
    print(f"{count} cases passed. Receiver rearmed after every frame.")


if __name__ == "__main__":
    asyncio.run(main())
