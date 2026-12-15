"""Run the hand-in on the model with a slow host (each write/read padded with
idle clocks, as SPI access on the RTL bench would be), then write a trace like
run_handin.py --trace.   python3 slowhost.py MSGS.json TRACE.txt [PAD]"""
import asyncio
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(TOP, "sw"))
sys.path.insert(0, os.path.join(TOP, "stranger", "kit"))
import r5common                               # noqa: E402
from pemu.bench import ModelBench             # noqa: E402
from run_handin import Recorder, _Msgs        # noqa: E402

PAD = int(sys.argv[3]) if len(sys.argv) > 3 else 150


class SlowBench(ModelBench):
    async def write(self, addr, value):
        await self.run(PAD)
        await ModelBench.write(self, addr, value)

    async def read(self, addr, pop=True):
        await self.run(PAD)
        return await ModelBench.read(self, addr, pop)


items = json.load(open(sys.argv[1]))
b = SlowBench()
rec = b.monitor(Recorder(b))
A = r5common.load(os.path.join(HERE, "handin.py"), "handin")
H = _Msgs([it["bits"] for it in items], 2_000_000, 1000)
problems, log = asyncio.run(r5common.run(b, H, A, [it["msg"] for it in items]))
print(b.cycles, "clocks; problems:", problems)
with open(sys.argv[2], "w") as f:
    for n, v in rec.changes:
        f.write(f"{n} {v:06x}\n")
