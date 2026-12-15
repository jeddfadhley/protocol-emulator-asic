"""Supplementary engine-only check. Run with PYTHONPATH=sw python3 stranger/morse/sweep.py."""

import asyncio
from itertools import product
import random

from pemu.bench import ModelBench
from pemu.model import Effects

import handin
from sender import generate, signal


async def check(words, changes, phase):
    bench = ModelBench()
    await handin.setup(bench)
    core = bench.core
    core.clock()  # restart pulse
    engine, mac = core.engines[0], core.mac
    assert mac.en and mac.owner == 0
    period = engine.clkdiv + 1
    pushed = []
    # Drive the synchronized level at each engine tick, varying tick phase.
    # No host traffic. MAC reads complete between ticks. Collect each PUSH
    # directly here, leaving DMA and host checks to the full kit runs.
    tick = phase
    for (start, value), (stop, _) in zip(changes, changes[1:]):
        level = value >> 8
        while tick < stop:
            fx = Effects()
            engine.execute(level, 0, core.imem[0], fx, mac)
            assert not (fx.oe_mask or fx.out_mask)
            if fx.mac_cmd is not None:
                mac.step(False, core.ram, fx.mac_cmd)
                for _ in range(2):
                    mac.step(True, core.ram)
                assert not mac.busy
            if fx.rx_push is not None:
                pushed.append(fx.rx_push)
            tick += period
    assert pushed == list(map(ord, "\0".join(words) + "\0")), (words, pushed)


async def main():
    for n, (speed, weight, jitter, idle) in enumerate(
            product([19, 21], [-0.1, 0.1], [-0.05, 0.05], [0, 7])):
        words, _ = generate("nominal", 100 + n)
        changes = signal(words, None, speed, weight, jitter, idle)
        await check(words, changes, n * 13 % 100)
    print("16 corners passed")
    for seed in range(10):
        words, changes = generate("mixed", seed, "É?")
        await check(words, changes, 11 * seed)
    print("10 jittered transmissions passed (52 payload characters)")
    await check(*generate("nominal", 42), 0)
    words = ["E" * 12] * 10
    await check(words, signal(words, random.Random(123), 21, 0.1, None, 0), 99)
    print("Nominal and 130 output words passed")


if __name__ == "__main__":
    asyncio.run(main())
