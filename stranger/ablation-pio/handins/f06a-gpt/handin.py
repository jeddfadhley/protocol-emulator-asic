"""TALLY receiver. Only the byte engine's FIFO goes to the host."""
import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_PIN_OE


HERE = os.path.dirname(os.path.abspath(__file__))
BYTE_ENGINE = 0
END = 0xffff
POLL_CLOCKS = 1500
UNFINISHED = 1 << 6
ERROR = 1 << 7


async def setup(bench):
    # uio[0] = symbol bit, [1] = end tag, [2] = byte stream to checker.
    # CLK and DAT are dedicated inputs 8 and 9.
    configs = [
        ("bytes", EngineConfig(in_base=0, jmp_pin=1, set_base=2,
                               set_count=1, out_base=2)),
        ("check", EngineConfig(in_base=2, jmp_pin=2, pull_thresh=9)),
        ("bursts", EngineConfig(in_base=9, jmp_pin=8, set_count=2)),
    ]
    for engine, (name, config) in enumerate(configs):
        program = assemble_file(os.path.join(HERE, name + ".pasm"))
        await bench.setup(engine, program, 0, config)
    await bench.write(A_PIN_OE, 7)
    await bench.start(7)


async def receive(bench, info):
    messages = []
    current = []
    # Reserve one FLAGS read. Each message contributes at least 5 to W.
    # Credit further payload bytes as the FIFO delivers them.
    remaining = 20 * info["messages"] + 63
    finish = bench.cycles + info["clocks"] + 300
    poll = min(bench.cycles + POLL_CLOCKS, finish)
    while True:
        if not remaining:
            return []
        if poll > bench.cycles:
            await bench.run(poll - bench.cycles)
        level = (await bench.status(BYTE_ENGINE) >> 8) & 7
        remaining -= 1
        for _ in range(level):
            if not remaining:
                return []
            word = await bench.pop(BYTE_ENGINE)
            remaining -= 1
            if word == END:
                messages.append(current)
                current = []
            else:
                if current:
                    remaining += 4
                current.append(word)
        if poll == finish or len(messages) == info["messages"]:
            break
        # Include SPI time in the interval between FIFO snapshots.
        poll = min(finish, poll + POLL_CLOCKS)
    if finish > bench.cycles:
        await bench.run(finish - bench.cycles)
    if (await bench.flags()) & (ERROR | UNFINISHED):
        return []
    return messages
