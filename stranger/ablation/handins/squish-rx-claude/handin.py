"""squish-rx: the firmware hands over tagged bytes; the host only groups them."""
import os

from pemu import EngineConfig, assemble_file

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = 8                    # ui_in[0]
SYMBOLS, BYTES, IDLE = 0, 1, 2
END, BAD = 0x200, 0x100     # end-of-message word; with BAD: it had an error


async def setup(bench):
    for engine, name, cfg in (
            (SYMBOLS, "symbols.pasm", EngineConfig(in_base=DATA)),
            (BYTES, "bytes.pasm", EngineConfig(in_base=DATA, pull_thresh=8)),
            (IDLE, "idle.pasm", EngineConfig(in_base=DATA, jmp_pin=DATA))):
        await bench.setup(engine, assemble_file(os.path.join(HERE, name)), 0, cfg)
    await bench.flag_clr(0xFF)
    await bench.start(1 << SYMBOLS | 1 << BYTES | 1 << IDLE)
    await bench.run(50)


async def receive(bench, info):
    k = info["messages"]
    stop = bench.cycles + info["clocks"] + 20_000
    # The FIFO's 4 words take over 1,400 clocks to overflow. Sleep less than
    # that, but long enough that the polls fit the read limit on a long signal.
    nap = max(400, min(1100, info["clocks"] // (40 + 12 * k)))
    messages, current, ended = [], [], 0
    while ended < k:
        word = await bench.pop(BYTES)
        if word == 0:                       # the FIFO was empty
            if bench.cycles > stop:
                break
            await bench.run(nap)
        elif word & END:
            ended += 1
            if not word & BAD:
                messages.append(current)
            current = []
        else:
            current.append(word & 0xFF)
    return messages
