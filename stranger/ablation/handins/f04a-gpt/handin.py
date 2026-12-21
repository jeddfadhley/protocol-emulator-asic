"""QUARUN receive host. Engine 0 supplies data, engine 1 supplies lengths."""

import os

from pemu import EngineConfig, assemble_file


HERE = os.path.dirname(os.path.abspath(__file__))


async def setup(bench):
    for engine, name in enumerate(("runs", "check", "guard")):
        program = assemble_file(os.path.join(HERE, name + ".pasm"))
        cfg = EngineConfig(in_base=8, jmp_pin=8, autopush=(engine == 0))
        await bench.setup(engine, program, 0, cfg)
    await bench.start(7)


async def receive(bench, info):
    end = bench.cycles + info["clocks"]
    data, lengths = [], []
    accounted = 0
    await bench.run(2000)
    while True:
        t = bench.cycles
        n = (await bench.status(0) >> 8) & 7
        for _ in range(n):
            data.append(await bench.pop(0))
        # Never put a fifth SPI operation into a four-operation slot.
        if n <= 2 and len(data) >= accounted + 2:
            size = await bench.pop(1)
            if size:
                lengths.append(size)
                accounted += (size + 1) // 2 + 1
        if len(lengths) == info["messages"] and len(data) == accounted:
            # The capture can include a long final idle. Leave the
            # engines listening through it for any error.
            await bench.run(max(0, end + 1000 - bench.cycles))
            break
        if t >= end + 1000:
            break
        await bench.run(max(0, t + 950 - bench.cycles))

    # Allow for any length records left in the independent second FIFO.
    for _ in range(4):
        size = await bench.pop(1)
        if not size:
            break
        lengths.append(size)
    if await bench.flags() & 0xC0:
        return []

    messages = []
    pos = 0
    for size in lengths:
        # MSB first. One extra flush follows the full words of
        # payload + check (empty or containing just the check).
        payload = []
        for i in range(size):
            w = data[pos + i // 2]
            payload.append((w >> (0 if i & 1 else 8)) & 255)
        pos += (size + 1) // 2 + 1
        messages.append(payload)
    return messages
