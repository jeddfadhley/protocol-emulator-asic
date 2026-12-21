"""Collect byte words and message delimiters from the SQUISH receiver."""

import os

from pemu import EngineConfig, assemble_file


HERE = os.path.dirname(os.path.abspath(__file__))
DATA = 8
END = 0xffff
PENDING = 0x10
ERRORS = 0xe0


async def setup(bench):
    programs = [
        ("decode", EngineConfig(jmp_pin=DATA, out_right=True,
                                autopush=True, push_thresh=8)),
        ("validate", EngineConfig(jmp_pin=DATA, out_right=True, y=129)),
        ("edges", EngineConfig(jmp_pin=DATA)),
    ]
    for engine, (name, config) in enumerate(programs):
        program = assemble_file(os.path.join(HERE, name + ".pasm"))
        await bench.setup(engine, program, 0, config)
    await bench.start(7)


async def receive(bench, info):
    result = []
    message = []
    start = bench.cycles
    end = start + info["clocks"]
    k = info["messages"]

    # Measure access times in the idle lead. A parallel bus read has
    # pre-read, load and commit, with any padding before the pre-read.
    # On SPI, start the read at the boundary to avoid an early snapshot.
    await bench.flag_clr(ERRORS)
    write_ticks = bench.cycles - start
    before = bench.cycles
    await bench.status(0)
    read_ticks = bench.cycles - before
    load_offset = read_ticks - 2 if read_ticks == write_ticks + 2 else 0

    # A sample at i reaches the engines at i+3 (bench drive and sync).
    # The validator clears PENDING at +256, visible one clock later.
    # Thus for a complete tail the clear is visible by end+10.
    snapshot = end + 10 - load_offset
    pending = None

    async def reserve_snapshot():
        nonlocal pending
        if pending is None and bench.cycles + read_ticks > snapshot:
            await bench.run(max(0, snapshot - bench.cycles))
            pending = await bench.flags() & PENDING

    # Of 16*k + 64 fixed reads, reserve k delimiters, calibration, two
    # flag reads and a final status. Each payload pop funds 3 more polls.
    polls = 15 * k + 60
    wake = start + 2000
    while True:
        if pending is None:
            if len(result) == k or not polls:
                wake = snapshot
            await bench.run(max(0, min(wake, snapshot) - bench.cycles))
            await reserve_snapshot()
        final = pending is not None
        if final:
            # Allow even the last possible flip to reach the error flags.
            await bench.run(max(0, end + 270 - bench.cycles))
        poll = bench.cycles
        count = (await bench.status(0) >> 8) & 7
        polls -= 1
        for _ in range(count):
            await reserve_snapshot()
            word = await bench.pop(0)
            if word == END:
                result.append(message)
                message = []
            else:
                message.append(word)
                polls += 3
        if final:
            break
        # Poll from the start of the previous transaction, including
        # the time spent reading words. Spread idle polls over long gaps.
        interval = 640
        if not count and not message and polls > 0:
            interval = max(800, (snapshot - poll) // polls)
        wake = poll + interval

    if pending or await bench.flags() & ERRORS:
        raise ValueError("Invalid SQUISH capture")
    return result
