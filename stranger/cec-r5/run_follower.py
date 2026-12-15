"""Run the hand-in like run_handin.py, plus a CEC follower model (TASK.md, "The
other side") that pulls directly-addressed ACK bits low for 1.5 ms.

    python3 stranger/cec/run_follower.py MSGS.json TRACE.txt
"""
import asyncio
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(TOP, "sw"))
sys.path.insert(0, os.path.join(TOP, "stranger", "kit"))
import r5common                              # noqa: E402
from pemu.bench import ModelBench            # noqa: E402
from run_handin import Recorder, _Msgs       # noqa: E402

MS = 50_000


class Follower:
    def __init__(self):
        self.n, self.prev, self.fall = 0, 1, None
        self.bits, self.hold_until, self.dst = None, -1, None

    def step(self, wires):
        lv = wires & 1
        if self.prev == 1 and lv == 0:
            self.fall = self.n
            if self.bits is not None and len(self.bits) % 10 == 9 and self.dst != 15:
                self.hold_until = self.n + int(1.5 * MS)
        if self.prev == 0 and lv == 1 and self.fall is not None:
            w = self.n - self.fall
            if w > 3.4 * MS:
                self.bits = []
            elif self.bits is not None:
                self.bits.append(1 if w < 1.0 * MS else 0)
                if len(self.bits) == 8:
                    self.dst = int("".join(map(str, self.bits[4:8])), 2)
        self.prev = lv
        self.n += 1
        return 1 if self.n <= self.hold_until else 0


def main():
    items = json.load(open(sys.argv[1]))
    msgs = [it["msg"] for it in items]
    H = _Msgs([it["bits"] for it in items], 50_000_000, 1000)
    A = r5common.load(os.path.join(HERE, "handin.py"), "handin")
    b = ModelBench()
    b.gpio(Follower())
    rec = b.monitor(Recorder(b))
    problems, log = asyncio.run(r5common.run(b, H, A, msgs))
    print(log, problems)
    with open(sys.argv[2], "w") as f:
        for n, v in rec.changes:
            f.write(f"{n} {v:06x}\n")


if __name__ == "__main__":
    main()
