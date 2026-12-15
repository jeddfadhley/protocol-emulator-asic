"""EM4305 downlink monitor. Engine 1 emits complete fields in wire order."""

import os

from pemu import EngineConfig, assemble_file


_HERE = os.path.dirname(os.path.abspath(__file__))
_COMMANDS = {1: "read", 2: "write", 3: "protect", 4: "login", 5: "disable"}


async def setup(bench):
    carrier = assemble_file(os.path.join(_HERE, "carrier.pasm"))
    fields = assemble_file(os.path.join(_HERE, "fields.pasm"))
    await bench.setup(0, carrier, 0, EngineConfig(clkdiv=7, timeout=124, y=1500))
    await bench.setup(1, fields, 0, EngineConfig(clkdiv=7, in_right=True))
    await bench.flag_clr(0b111)
    await bench.start(0b11)


async def receive(bench, info):
    # Bound the capture even if the recording includes a long low tail.
    # Allow 405 clocks/FC, plus 10,000 clocks for lead and startup.
    max_fc = 600 + info["messages"] * (60 + 57 * 45 + 600)
    end = bench.cycles + min(info["clocks"], 10_000 + 405 * max_fc)

    # One frame fits the four-word FIFO. Even the shortest steady field
    # between frames exceeds a poll interval plus five SPI transactions.
    words = []
    while bench.cycles < end:
        await bench.run(min(100_000, end - bench.cycles))
        available = (await bench.status(1) >> 8) & 7
        for _ in range(available):
            words.append(await bench.pop(1))

    messages = []
    fields = iter(words)
    for code in fields:
        cmd = _COMMANDS[code]
        msg = {"cmd": cmd}
        if cmd in ("read", "write"):
            msg["addr"] = next(fields)
        if cmd != "read":
            msg["data"] = next(fields) | (next(fields) << 16)
        messages.append(msg)
    return messages
