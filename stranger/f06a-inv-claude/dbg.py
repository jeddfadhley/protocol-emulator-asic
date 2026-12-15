"""Debug: play a signal into the hand-in on the model and dump the RAM words."""
import asyncio
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(TOP, "sw"))
sys.path.insert(0, os.path.join(TOP, "stranger", "kit"))
import rxcommon  # noqa: E402
from pemu.bench import ModelBench  # noqa: E402

sys.path.insert(0, HERE)
import handin  # noqa: E402


def samples_of(path):
    ch = [tuple(int(x, 16) if i else int(x) for i, x in enumerate(l.split()[:2]))
          for l in open(path) if l.strip()]
    s = []
    for (c0, v), (c1, _) in zip(ch, ch[1:]):
        s += [v] * (c1 - c0)
    return s


async def main(sig):
    b = ModelBench()
    smp = samples_of(sig)
    pb = rxcommon.Playback(smp, 3 << 16).attach(b)
    await handin.setup(b)
    pb.start()
    await b.run(2000 + len(smp) + 3000)
    n = (await b.read(0x74, pop=False)) & 0x3FF
    await b.write(0x68, 0)
    words = [await b.read(0x69) for _ in range(n)]
    print(" ".join(f"{w:04x}" for w in words))
    print("flags", await b.read(0x61, pop=False))


asyncio.run(main(sys.argv[1]))
