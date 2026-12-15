"""Run the hand-in with every host access slowed to about an SPI word's time
(as on the RTL bench), then write a trace like run_handin.py.

    python3 stranger/miller/slowhost.py MSGS.json TRACE.txt [clocks_per_access]
"""
import asyncio
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(TOP, "sw"))
sys.path.insert(0, os.path.join(TOP, "stranger", "kit"))
import r5common                                     # noqa: E402
from pemu.bench import ModelBench                   # noqa: E402
from run_handin import Recorder, _Msgs              # noqa: E402


class SlowBench(ModelBench):
    slow = 250

    async def write(self, addr, value):
        for _ in range(self.slow):
            self._cycle()
        self._cycle(we=True, addr=addr, wdata=value)

    async def read(self, addr, pop=True):
        for _ in range(self.slow):
            self._cycle()
        return await super().read(addr, pop)


def main(msgs_path, out, slow=250):
    items = json.load(open(msgs_path))
    SlowBench.slow = int(slow)
    b = SlowBench()
    rec = b.monitor(Recorder(b))
    A = r5common.load(os.path.join(HERE, "handin.py"), "handin")
    H = _Msgs([int(it["bits"]) for it in items], 50_000_000, 1000)
    problems, log = asyncio.run(r5common.run(b, H, A, [it["msg"] for it in items]))
    print("problems:", problems or "none")
    with open(out, "w") as f:
        for n, v in rec.changes:
            f.write(f"{n} {v:06x}\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
