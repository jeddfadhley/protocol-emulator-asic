"""Shared setup and sampling for the runnable programming recipes."""

from pathlib import Path

from pemu import assemble_file


async def setup(bench, demo_file, cfg):
    program = assemble_file(Path(demo_file).with_name("recipe.pasm"))
    await bench.setup(0, program, 0, cfg)


async def capture(bench, clocks, sample):
    trace = []
    for _ in range(clocks):
        await bench.run(1)
        trace.append(sample())
    return trace
