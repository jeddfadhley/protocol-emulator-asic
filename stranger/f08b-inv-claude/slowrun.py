"""Like run_tx.py, but every host access first idles SLOW clocks (as the
RTL's SPI accesses take ~220 clocks). Usage: slowrun.py MSGS.json TRACE SLOW"""
import asyncio
import json
import os
import sys

TOP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, os.path.join(TOP, "sw"))
sys.path.insert(0, os.path.join(TOP, "stranger", "kit"))
import txcommon  # noqa: E402
import run_tx  # noqa: E402
from pemu.bench import ModelBench  # noqa: E402

items = json.load(open(sys.argv[1]))
slow = int(sys.argv[3])
b = ModelBench()
w0, r0 = b.write, b.read


async def w(a, v):
    await b.run(slow)
    await w0(a, v)


async def r(a, pop=True):
    await b.run(slow)
    return await r0(a, pop)
b.write, b.read = w, r
rec = b.monitor(run_tx.Recorder(b))
H = run_tx._Msgs([8 * len(it["msg"]) for it in items], 16_000_000, 100_000)
A = txcommon.load(os.path.join(TOP, "stranger", "f08b", "handin.py"), "handin")
probs, log = asyncio.run(txcommon.run(b, H, A, [it["msg"] for it in items]))
with open(sys.argv[2], "w") as f:
    for n, v in rec.changes:
        f.write(f"{n} {v:06x}\n")
print(txcommon.run.setup_end, b.cycles, "problems:", probs)
