"""SQUISH receiver. Engine 0 emits complete bytes and explicit delimiters."""

import os

from pemu import EngineConfig, assemble_file

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = 8
END = 0xffff
ERROR = 1 << 7
POLL_CLOCKS = 900


async def setup(bench):
    def program(name):
        return assemble_file(os.path.join(HERE, name + ".pasm"))

    await bench.setup(0, program("decode"), 0, EngineConfig(
        in_base=0, out_right=True, side_base=5, jmp_pin=6,
        autopush=True, push_thresh=8))
    await bench.setup(1, program("measure"), 0, EngineConfig(
        out_count=5, set_count=5, jmp_pin=DATA))
    await bench.setup(2, program("edge"), 0, EngineConfig(
        in_base=4, out_right=True, set_base=6, set_count=1, jmp_pin=DATA))
    await bench.write(0x64, 0x60)  # PIN_OE for data-bit strobe and byte boundary
    await bench.start(7)


async def receive(bench, info):
    start = bench.cycles
    end = start + info["clocks"]
    # Measure the transport during the guaranteed idle lead.
    await bench.flag_clr(ERROR)
    write_clocks = bench.cycles - start
    await bench.status(0)
    read_clocks = bench.cycles - start - write_clocks

    # Supply a single end-of-capture token. Playback, synchronisation
    # and the measure program's pipeline put its test 9 clocks after
    # the nominal boundary. A simultaneous write is seen one tick later.
    # Model writes land on their last clock. For a symmetric SPI port
    # allow at least 23 SCK periods before the last bit of a write.
    latency = write_clocks - 1 if read_clocks == write_clocks + 2 else 23 * 8
    mark = end + 9 - latency

    messages = []
    message = []
    # Reserve a full final drain, the flag read and the probe above.
    # Each delivered byte earns four more reads under the W rule.
    credit = 16 * info["messages"] + 64 - 7

    async def collect(deadline):
        nonlocal credit, message
        status = await bench.status(0)
        credit -= 1
        level = (status >> 8) & 7
        for _ in range(level):
            if credit <= 0 or bench.cycles + read_clocks > deadline:
                break
            word = await bench.pop(0)
            credit -= 1
            if word == END:
                messages.append(message)
                message = []
            else:
                message.append(word)
                credit += 4
        return level

    while credit > 0 and bench.cycles + read_clocks <= mark:
        now = bench.cycles
        level = await collect(mark)
        interval = POLL_CLOCKS
        if not level and not message:
            # Spread idle polls across unusually long recordings.
            interval = max(interval, (mark - now) // (credit + 1))
        delay = min(now + interval, mark) - bench.cycles
        if delay > 0:
            await bench.run(delay)

    if bench.cycles < mark:
        await bench.run(mark - bench.cycles)
    await bench.push(1, 0)
    await bench.run(300)
    credit += 5
    await collect(bench.cycles + 5 * read_clocks)
    if await bench.flags() & ERROR:
        return []
    return messages
