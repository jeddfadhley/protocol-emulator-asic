"""Throughput check: play a signal and record engine 1's ring backlog.

    python3 stranger/f13a/backlog.py SIGNAL.txt

Prints the largest number of ring words engine 0 had written that engine 1
had not yet read (the ring holds 128), and the clocks engine 1 needed after
the signal's last edge to finish. Model only; reads the model's state.
"""
import asyncio
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
sys.path.insert(0, os.path.join(HERE, "..", "kit"))
import rxcommon                       # noqa: E402
from pemu.bench import ModelBench     # noqa: E402

changes = [(int(c), int(v, 16)) for c, v in (ln.split()[:2] for ln in open(sys.argv[1])
                                              if ln.strip() and not ln.startswith("#"))]
samples = []
for (c0, v), (c1, _) in zip(changes, changes[1:]):
    samples.extend([v] * (c1 - c0))
H = rxcommon.load(os.path.join(HERE, "handin.py"), "handin")


class Probe:
    def __init__(self, bench):
        self.b, self.written, self.last_addr, self.worst, self.n = bench, 0, 0, 0, 0
        self.read = 0
        self.last_p = None

    def step(self, wires):
        core = self.b.core
        a = core.dch[0].addr & 127
        self.written += (a - self.last_addr) & 127
        self.last_addr = a
        e = core.engines[1]
        # P is in CRC V, or in H while the halves are swapped; take the one near the count
        d = min((self.written - p) & 0xFFFF for p in (e.crc, e.crc_x))
        self.worst = max(self.worst, d)


async def main():
    b = ModelBench()
    pb = rxcommon.Playback(samples, 1 << 16).attach(b)
    pr = Probe(b)
    b.monitor(pr)
    await H.setup(b)
    pb.start()
    await b.run(2000 + len(samples) + 20000)
    print(f"ring words written {pr.written}, largest backlog {pr.worst} (ring 128)")


asyncio.run(main())
