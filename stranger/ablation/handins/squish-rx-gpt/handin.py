"""Receive tagged bytes from Chronium. No samples cross the host interface."""

import os

from pemu import EngineConfig, assemble_file

HERE = os.path.dirname(os.path.abspath(__file__))
LONG = 1 << 4
ERROR = 1 << 7


async def setup(bench):
    for engine, name in enumerate(("bytes", "symbols", "guard")):
        program = assemble_file(os.path.join(HERE, name + ".pasm"))
        await bench.setup(engine, program, 0, EngineConfig(in_base=8, jmp_pin=8))
    await bench.start(0b111)


async def receive(bench, info):
    end = bench.cycles + info["clocks"]
    before = bench.cycles
    await bench.flag_set(LONG)  # initial idle, before the first sample
    write_ticks = bench.cycles - before

    # Empty FIFO reads are atomic and return zero. After an empty read
    # allow four FIFO slots to cover the time to the next service.
    messages = []
    current = []
    # Reserve one read per byte, one final empty read and a flag read.
    # Each byte beyond the guaranteed first per message earns 3 more.
    empty_budget = 19 * info["messages"] + 62
    read_ticks = None
    closed = False
    while True:
        if not closed and bench.cycles >= end + 48:
            # The playback device drives a sample one clock later and
            # the input synchronizer adds two. Tell the engine how late
            # this end marker will arrive relative to a hypothetical
            # flip just beyond the capture.
            latency = write_ticks
            if read_ticks == write_ticks:
                # SPI can commit the write before the call returns.
                latency = 23 * 8
            await bench.push(1, bench.cycles + latency - (end + 3))
            closed = True
            await bench.run(64)

        start = bench.cycles
        word = await bench.pop(0)
        read_ticks = bench.cycles - start
        if word:
            if current:
                empty_budget += 3
            current.append(word >> 2)
            if word & 2:
                messages.append(current)
                current = []
        elif closed:
            break
        else:
            remaining = end + 48 - start
            interval = max(1100, (remaining + empty_budget - 1) // empty_budget)
            empty_budget -= 1
            await bench.run(max(0, min(interval, remaining) - read_ticks))

    if await bench.flags() & ERROR:
        raise ValueError("Invalid SQUISH capture")
    return messages
