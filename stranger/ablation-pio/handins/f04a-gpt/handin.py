"""QUARUN receiver. Engine 0 delivers packed bytes, engine 1 frame lengths."""
import os

from pemu import EngineConfig, assemble_file


HERE = os.path.dirname(os.path.abspath(__file__))


async def setup(bench):
    configs = [
        ("frame", EngineConfig(jmp_pin=8, out_base=6, set_base=5, set_count=3,
                               side_base=5, out_right=True, autopush=True)),
        ("check", EngineConfig(jmp_pin=6, in_base=7)),
        ("timer", EngineConfig(jmp_pin=5, set_count=5)),
    ]
    for engine, (name, cfg) in enumerate(configs):
        program = assemble_file(os.path.join(HERE, name + ".pasm"))
        await bench.setup(engine, program, 0, cfg)
    # Enable only spare bidirectional pads, used for engine-to-engine signals.
    await bench.write(0x64, 0xff)  # PIN_OE
    await bench.run(4)
    await bench.start(7)


async def receive(bench, info):
    count = info["messages"]
    if not count:
        return []
    words = []
    descriptors = []
    end = bench.cycles + info["clocks"] + 650
    await bench.run(2000)
    pending = False
    reads = 0
    while True:
        # A b-byte message contributes ceil(b/2)+1 words on engine 0.
        # Bound W from below even while lengths are outstanding. Reserve
        # room for a full FIFO service and the final flag read.
        min_w = max(5 * count, 2 * len(words) + count)
        if reads + 6 > 4 * min_w + 64:
            return []
        tick = bench.cycles
        level = (await bench.status(0) >> 8) & 7
        reads += 1 + level
        if not level and len(descriptors) == count:
            await bench.run(max(0, end - bench.cycles))
            break
        for _ in range(level):
            words.append(await bench.pop(0))
        # Allow the length FIFO a service slot after a batch of data.
        # Empty reads give zero. Complete descriptors are always nonzero.
        if pending and level <= 2:
            desc = await bench.pop(1)
            reads += 1
            if desc:
                descriptors.append(desc)
            pending = False
        pending = pending or bool(level)
        if tick >= end and not level:
            break
        await bench.run(max(0, 1000 - (bench.cycles - tick)))

    if await bench.flags() & 0xe0:
        return []
    result = []
    pos = 0
    for desc in descriptors:
        if desc & 0xff80:  # firmware length error field
            return []
        size = ((desc >> 3) & 15) + 1
        # The check either shares a word with the last payload byte or
        # occupies the final flush word. Every frame has a flush word.
        msg = []
        for word in words[pos:pos + (size + 1) // 2]:
            msg.extend((word >> 8, word & 255))
        pos += (size + 1) // 2 + 1
        result.append(msg[:size])
    return result
