"""TALLY receiver. Only completed payload bytes and commit words cross SPI."""
import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_MAC_CTRL


HERE = os.path.dirname(os.path.abspath(__file__))


async def setup(bench):
    await bench.setup(0, assemble_file(os.path.join(HERE, "bytes.pasm")),
                      0, EngineConfig(pull_thresh=8))
    await bench.setup(1, assemble_file(os.path.join(HERE, "bursts.pasm")),
                      0, EngineConfig(in_base=9, jmp_pin=8))
    await bench.setup(2, assemble_file(os.path.join(HERE, "dat.pasm")),
                      0, EngineConfig(in_base=8, jmp_pin=9))
    await bench.write(A_MAC_CTRL, 4)  # enable, owner 0
    await bench.start(7)


async def receive(bench, info):
    end = bench.cycles + info["clocks"] + 650
    messages = []
    pending = []
    # Reserve one read for FLAGS. Each message has at least one byte.
    k = info["messages"]
    credit = 20 * k + 63
    poll = bench.cycles + 3500
    while True:
        target = min(poll, end)
        if target > bench.cycles:
            await bench.run(target - bench.cycles)
        final = bench.cycles >= end
        poll = bench.cycles + 1500
        if credit < 1:
            return []
        count = (await bench.status(0) >> 8) & 7
        credit -= 1
        for _ in range(count):
            if credit < 1:
                return []
            credit -= 1
            word = await bench.pop(0)
            if word == 0xffff:
                messages.append(pending)
                pending = []
            else:
                if pending and len(messages) < k:
                    credit += 4
                pending.append(word)
        if k and len(messages) == k:
            poll = end
        if final:
            break
    await bench.push(2, 1)  # tell the DAT monitor to check the held last sample
    await bench.run(40)
    # Expect idle/end, allow DAT activity in the trailing idle period.
    if (await bench.flags() & ~0x40) != 0x10 or pending:
        return []
    return messages
