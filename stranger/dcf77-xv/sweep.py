"""Supplement the full runner with a fast engine-only test at every tick phase.

Run from the repository root with PYTHONPATH=sw python3 stranger/dcf77/sweep.py.
Drive the already synchronized input and collect PUSH effects directly.
"""
import asyncio
from datetime import date

from pemu.bench import ModelBench
from pemu.model import Effects

import handin
from sender import message, signal


async def check_phase(phase):
    bench = ModelBench()
    await handin.setup(bench)
    await bench.run(1)  # restart
    engine = bench.core.engines[0]
    code = bench.core.imem[0]
    period = engine.clkdiv + 1
    assert period == 250

    # Cover every BCD value, each weekday and all valid flag combinations.
    i = phase
    year, month = i % 100, 1 + i % 12
    day = 29 + (i // 12) % 3 if month == 1 else 1 + i % 28
    weekday = date(2000 + year, month, day).isoweekday()
    msg = message(1 << (i % 14), i & 1, i >> 1 & 1, i >> 2 & 1, i >> 3 & 1,
                  i % 60, i % 24, day, weekday, month, year)
    changes = list(signal([msg], "close"))
    tick = phase
    words = []
    for (_, value), (end, _) in zip(changes, changes[1:]):
        while tick < end:
            fx = Effects()
            engine.execute(value >> 8, 0, code, fx)
            assert not (fx.out_mask or fx.oe_mask)
            if fx.rx_push is not None:
                words.append(fx.rx_push)
            tick += period
    flags = sum(msg[name] << b for b, name in enumerate(
        ("call", "summer_announce", "cest", "cet", "leap_announce")))
    expected = [msg["special"], flags, msg["minute"], msg["hour"], day, weekday, month, year]
    assert words == expected, (phase, words, expected)
    return msg


async def main():
    rows = [await check_phase(p) for p in range(250)]
    for name, first, last in [("minute", 0, 59), ("hour", 0, 23), ("day", 1, 31),
                              ("weekday", 1, 7), ("month", 1, 12), ("year", 0, 99)]:
        assert {row[name] for row in rows} == set(range(first, last + 1)), name
    print("250 phases passed, including all values of each time and date field")


if __name__ == "__main__":
    asyncio.run(main())
