"""Debug: run a signal through the hand-in's firmware and print the raw words
next to what the reference decoder expects.  python3 dbg.py SIGNAL MSGS"""
import asyncio
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(TOP, "sw"))
sys.path.insert(0, os.path.join(TOP, "stranger", "kit"))
import rxcommon  # noqa: E402
import run_receive  # noqa: E402
from pemu.bench import ModelBench  # noqa: E402
from pemu.model import A_DMA0_ADDR  # noqa: E402
import gen  # noqa: E402

handin = rxcommon.load(os.path.join(HERE, "handin.py"), "handin")


async def main():
    samples = run_receive.read_signal(sys.argv[1])
    msgs = [it["msg"] for it in json.load(open(sys.argv[2]))]
    b = ModelBench()
    pb = rxcommon.Playback(samples, 1 << 16).attach(b)
    await handin.setup(b)
    pb.start()
    await b.run(len(samples) + 6000)
    n = (await b.read(A_DMA0_ADDR, pop=False)) & 0x3FF
    words = await b.ram_read(0, n)
    exp = []
    for m in msgs:
        exp += m + [gen.check_byte(m), 0xFFFF]
    print("got:", [hex(w) for w in words])
    print("exp:", [hex(w) for w in exp])


asyncio.run(main())
