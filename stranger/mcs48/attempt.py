"""MCS-48 external program memory fetches, driven by PEMU firmware.

The firmware (mcs48_fetch.pasm) produces the whole bus cycle: ALE pulse with
the 12-bit address on D0-D7/A8-A11, then a /PSEN low pulse with the data byte
on D0-D7. The host only pushes (address, data) pairs drawn from rng."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402

ALE, PSEN = 12, 13
DIV = 1                                     # 2 clocks per tick
DECODER = "mcs48"
CHANNELS = {"ale": ALE, "psen": PSEN,
            **{f"d{i}": i for i in range(8)},
            **{f"a{i}": i for i in range(8, 12)}}
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "romdata"


async def scenario(b, rng):
    n = 24
    fetches = [(rng.randrange(4096), rng.randrange(256)) for _ in range(n)]
    prog = assemble_file(os.path.join(HERE, "mcs48_fetch.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=0, out_count=12, side_base=ALE,
                       out_right=True)
    await b.setup(0, prog, 0, cfg)
    await b.start(1)
    words = []
    for a, d in fetches:
        words += [a, d]
    await b.send(0, words)
    await b.run(200)                        # let the last fetches finish
    return [f"{a:04X}:{d:02X}" for a, d in fetches]
