"""Capture a low pulse, the bus release, and the level read back."""

import asyncio

from pemu import EngineConfig
from pemu.bench import ModelBench
from pemu.model import A_PIN_CLR, A_PIN_OE
from pemu.periph import resolve
from recipes import capture, setup

PIN = 0


async def run():
    bench = ModelBench()
    await setup(bench, __file__, EngineConfig(set_base=PIN, set_count=1, in_base=PIN))
    await bench.write(A_PIN_OE, 0)
    await bench.write(A_PIN_CLR, 1 << PIN)
    await bench.start(1)
    await bench.flag_set(1)

    def sample():
        core = bench.core
        wires, _, _ = resolve(core.pin_out, core.pin_oe, bench.dev_low, bench.ui_drive)
        return (core.pin_oe >> PIN) & 1, (wires >> PIN) & 1

    trace = await capture(bench, 14, sample)
    return trace, await bench.drain(0, 1)


if __name__ == "__main__":
    print(asyncio.run(run()))
