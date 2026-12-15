"""Setup check: assemble blink.pasm and run it on the chip's reference model.

    python3 selfcheck.py        (on Windows: py selfcheck.py)

Prints "SELFCHECK OK" when Python, the assembler and the model work. It does
not touch your task: blink.pasm only toggles one pin.
"""
import sys

if sys.version_info < (3, 10):
    sys.exit("SELFCHECK FAILED: Python 3.10 or newer is needed; this is "
             + sys.version.split()[0])

import asyncio                                    # noqa: E402
import os                                         # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "sw"))
from pemu import assemble_file, EngineConfig      # noqa: E402
from pemu.bench import ModelBench                 # noqa: E402


class Pin8:
    """Records uo_out[0] (bit 8 of the bench's pin value) on every clock."""

    def __init__(self):
        self.samples = []

    def step(self, wires):
        self.samples.append(wires >> 8 & 1)


async def main():
    prog = assemble_file(os.path.join(HERE, "blink.pasm"))
    print(f"Python {sys.version.split()[0]}; assembled blink.pasm: {len(prog.code)} instructions")
    bench = ModelBench()
    pin = bench.monitor(Pin8())
    # every host write takes one clock on the model
    await bench.setup(0, prog, 0, EngineConfig(clkdiv=0, set_base=8, set_count=1))
    await bench.start(1)
    writes = bench.cycles
    await bench.run(400)
    s = pin.samples
    edges = [i for i in range(1, len(s)) if s[i] != s[i - 1]]
    gaps = {b - a for a, b in zip(edges[2:], edges[3:])}
    print(f"ran {bench.cycles} clocks ({writes} for the host writes, then 400); pin uo_out[0] changed {len(edges)} times; "
          f"half periods seen: {sorted(gaps)} clocks")
    if len(edges) >= 20 and gaps == {8}:
        print("SELFCHECK OK")
        return 0
    print("SELFCHECK FAILED: expected a steady 8-clock half period")
    return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
