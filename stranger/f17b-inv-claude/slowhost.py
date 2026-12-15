"""Run the hand-in with every host access stretched to ~220 clocks (as over SPI),
then write a trace like run_tx.py.   python3 slowhost.py MSGS.json OUT.txt"""
import asyncio
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(TOP, "sw"))
sys.path.insert(0, os.path.join(TOP, "stranger", "kit"))
import txcommon  # noqa: E402
import run_tx  # noqa: E402
from pemu.bench import ModelBench  # noqa: E402


class SlowBench(ModelBench):
    async def write(self, addr, value):
        await ModelBench.run(self, 219)
        await ModelBench.write(self, addr, value)

    async def read(self, addr, pop=True):
        await ModelBench.run(self, 217)
        return await ModelBench.read(self, addr, pop)


items = json.load(open(sys.argv[1]))
H = run_tx._Msgs([it["bits"] for it in items], 16_000_000, 100_000)
A = txcommon.load(os.path.join(HERE, "handin.py"), "handin")
b = SlowBench()
rec = b.monitor(run_tx.Recorder(b))
problems, log = asyncio.run(txcommon.run(b, H, A, [it["msg"] for it in items]))
print("problems:", problems, "setup_end", txcommon.run.setup_end, "clocks", b.cycles)
with open(sys.argv[2], "w") as f:
    for n, v in rec.changes:
        f.write(f"{n} {v:06x}\n")
