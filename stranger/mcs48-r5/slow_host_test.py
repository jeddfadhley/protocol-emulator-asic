"""Like run_handin.py, but every host access first waits ~200 clocks (as SPI
does on the RTL), plus optional random idle between messages.

    python3 stranger/mcs48/slow_host_test.py MSGS.json TRACE.txt [gap_max]
"""
import asyncio
import json
import os
import random
import sys

TOP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, os.path.join(TOP, "sw"))
sys.path.insert(0, os.path.join(TOP, "stranger", "kit"))
import r5common                       # noqa: E402
import run_handin                     # noqa: E402
from pemu.bench import ModelBench     # noqa: E402

items = json.load(open(sys.argv[1]))
gap = int(sys.argv[3]) if len(sys.argv) > 3 else 0
rng = random.Random(7)
b = ModelBench()
rec = b.monitor(run_handin.Recorder(b))
w0, r0 = b.write, b.read


async def w(a, v):
    await b.run(200)
    await w0(a, v)


async def r(a, pop=True):
    await b.run(200)
    return await r0(a, pop)


b.write, b.read = w, r
A = r5common.load(os.path.join(TOP, "stranger", "mcs48", "handin.py"), "h")
inner_send = A.send


async def send(bench, msg):
    if gap:
        await bench.run(rng.randrange(gap))
    await inner_send(bench, msg)


A.send = send
H = run_handin._Msgs([it["bits"] for it in items], 50_000_000, 1000)
p, log = asyncio.run(r5common.run(b, H, A, [it["msg"] for it in items]))
print("problems:", p)
with open(sys.argv[2], "w") as f:
    f.writelines(f"{n} {v:06x}\n" for n, v in rec.changes)
