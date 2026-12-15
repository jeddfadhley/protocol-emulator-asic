"""Debug aid: play SIGNAL.txt into the firmware and dump the output words.
python3 stranger/f03b/dump.py SIGNAL.txt [extra_clocks]   (from the repo root)"""
import asyncio
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
sys.path.insert(0, os.path.join(HERE, "..", "kit"))
import rxcommon                     # noqa: E402
import run_receive                  # noqa: E402
from pemu.bench import ModelBench   # noqa: E402

s = run_receive.read_signal(sys.argv[1])
extra = int(sys.argv[2]) if len(sys.argv) > 2 else 4000
A = rxcommon.load(os.path.join(HERE, "handin.py"), "h")
b = ModelBench()


async def go():
    await A.setup(b)
    pb = rxcommon.Playback(s, 1 << 16).attach(b)
    pb.start(0)
    await b.run(len(s) + extra)
    e = b.core.engines[0]
    print("pc", e.pc, "flags", b.core.flags if hasattr(b.core, "flags") else "?")
    print([hex(w) for w in b.core.ram[800:1000] if w])

asyncio.run(go())
