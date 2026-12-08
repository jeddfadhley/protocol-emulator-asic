"""Return the left-justified XOR of each pair of bytes."""

import asyncio

from pemu import EngineConfig
from pemu.bench import ModelBench
from recipes import setup

PAIRS = (0xA63C, 0x5555, 0x11FE)


async def run():
    bench = ModelBench()
    await setup(bench, __file__, EngineConfig(crc_out=True, crc_poly=0x0100))
    for pair in PAIRS:
        await bench.push(0, pair)
    await bench.start(1)
    # Count from the enable write, including the restart clock.
    push_clocks = []
    for clock in range(1, 37 * len(PAIRS) + 2):
        await bench.run(1)
        if len(bench.core.engines[0].rxf) > len(push_clocks):
            push_clocks.append(clock)
    return await bench.drain(0, len(PAIRS)), push_clocks


if __name__ == "__main__":
    words, clocks = asyncio.run(run())
    print("XOR bytes", [f"{word >> 8:02x}" for word in words])
    print("Parity bits", [word.bit_count() % 2 for word in words])
    print("Push clocks", clocks)
