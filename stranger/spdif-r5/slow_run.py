"""Like run_handin.py, but every host write costs W clocks and every read R
clocks (a stand-in for SPI on the RTL bench, whose speed is not given here).
    python3 stranger/spdif/slow_run.py MSGS.json TRACE.txt W R [burst]"""
import asyncio
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(TOP, "sw"))
sys.path.insert(0, os.path.join(TOP, "stranger", "kit"))
import r5common                              # noqa: E402
import run_handin                            # noqa: E402
from pemu.bench import ModelBench            # noqa: E402

msgs_path, out, W, R = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
burst = len(sys.argv) > 5


class Slow(ModelBench):
    async def write(self, addr, value):
        await self.run(W - 1)
        self._cycle(we=True, addr=addr, wdata=value)

    async def read(self, addr, pop=True):
        await self.run(R - 3)
        return await super().read(addr, pop)


if burst:
    async def write_burst(self, addr, values):     # one command byte, then 16 bits a word
        await self.run(64)
        for v in values:
            await self.run(127)
            self._cycle(we=True, addr=addr, wdata=v)
    Slow.write_burst = write_burst

items = json.load(open(msgs_path))
H = run_handin._Msgs([int(it["bits"]) for it in items], 50_000_000, 1000)
A = r5common.load(os.path.join(HERE, "handin.py"), "handin")
b = Slow()
rec = b.monitor(run_handin.Recorder(b))
problems, log = asyncio.run(r5common.run(b, H, A, [it["msg"] for it in items]))
print(b.cycles, "clocks;", "host rule OK" if not problems else problems)
with open(out, "w") as f:
    for n, v in rec.changes:
        f.write(f"{n} {v:06x}\n")
