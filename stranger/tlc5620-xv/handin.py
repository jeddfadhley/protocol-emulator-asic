"""Listen for TLC5620 LOAD-controlled updates on engine 0."""

import os

from pemu import EngineConfig, assemble_file


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "receiver.pasm"))
    config = EngineConfig(clkdiv=0, in_base=9, jmp_pin=10, out_right=True)
    await bench.setup(0, program, 0, config)
    await bench.start(1)


async def receive(bench, info):
    messages = []
    while len(messages) < info["messages"]:
        level = ((await bench.status(0)) >> 8) & 7
        if not level:
            # Limit empty polls on slow signals. Four FIFO slots cover
            # the pause and SPI latency even for LOADs 522 clocks apart.
            await bench.run(800)
            continue
        for _ in range(level):
            word = await bench.pop(0)
            messages.append({
                "dac": (word >> 9) & 3,
                "rng": (word >> 8) & 1,
                "value": word & 0xff,
            })
    return messages
