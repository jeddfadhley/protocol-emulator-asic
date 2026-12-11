"""Run the hand-in with a slow host (each write/read costs extra idle clocks,
like SPI on the RTL) and random gaps before send(); write a trace like
run_handin.py.  python3 slowrun.py MSGS.json TRACE.txt SEED WRITE_COST"""
import asyncio
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(TOP, "stranger", "kit"))
import run_handin as R  # noqa: E402  (puts sw/ on the path)
import r5common  # noqa: E402
from pemu.bench import ModelBench  # noqa: E402


def main(msgs_path, trace, seed, cost):
    rng, cost = random.Random(int(seed)), int(cost)
    items = json.load(open(msgs_path))
    msgs = [it["msg"] for it in items]
    H = R._Msgs([it["bits"] for it in items], 50_000_000, 1000)
    A = r5common.load(os.path.join(HERE, "handin.py"), "handin")
    b = ModelBench()
    rec = b.monitor(R.Recorder(b))
    w0, r0 = b.write, b.read

    async def w(a, v):
        await w0(a, v)
        await b.run(cost)

    async def rd(a, pop=True):
        v = await r0(a, pop)
        await b.run(cost)
        return v
    b.write, b.read = w, rd
    send0 = A.send

    async def send(bench, m):
        await bench.run(rng.choice([0, 0, 1, 5, 50, 300, 1000, 3000, 7000]))
        await send0(bench, m)
    A.send = send
    problems, log = asyncio.run(r5common.run(b, H, A, msgs))
    with open(trace, "w") as f:
        for n, v in rec.changes:
            f.write(f"{n} {v:06x}\n")
    print("problems:", problems or "none")


if __name__ == "__main__":
    main(*sys.argv[1:5])
