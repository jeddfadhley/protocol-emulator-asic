"""Chronium SEESAW receiver."""
import os

from pemu import EngineConfig, assemble_file

HERE = os.path.dirname(os.path.abspath(__file__))


async def setup(bench):
    for engine, name, cfg in (
        (0, "frame", EngineConfig(in_base=8, jmp_pin=9, out_right=True, pull_thresh=8)),
        (1, "check", EngineConfig()),
        (2, "edges", EngineConfig(in_base=9, jmp_pin=8)),
    ):
        await bench.setup(engine, assemble_file(os.path.join(HERE, name + ".pasm")), 0, cfg)
    await bench.push(2, 151 - 17)
    await bench.push(2, 500 - 17)
    await bench.start(7)


async def receive(bench, info):
    result = []
    fields = []
    quoted = False
    start = bench.cycles
    await bench.run(2000)
    while len(result) < info["messages"]:
        before = bench.cycles
        word = await bench.pop(0)
        if not word:
            if before > start + info["clocks"] + 600:
                break
            # Space empty polls. Drain back-to-back while data is available.
            period = 720 if bench.cycles - before < 100 else 660
            await bench.run(max(0, period - (bench.cycles - before)))
        elif word < 0xfffb:
            fields.extend((255 if quoted else word >> 8, word & 255))
            quoted = False
        elif word == 0xffff:
            fields.extend((0, 0))
        elif word == 0xfffe:
            quoted = True
        else:
            if word != 0xfffb:
                # The engine says whether it included C in the last pair.
                data = fields[1:-1] if word == 0xfffd else fields[1:]
                result.append({"tag": fields[0], "data": data})
            fields = []
            quoted = False  # a standalone C may have been FF
    return result
