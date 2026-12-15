"""Timing probe: plays a signal into the hand-in on the model and checks,
for every rising edge, (1) which sample the detecting wait saw (lateness),
(2) that the segmented wait (re)starts exactly 49 ticks after the detection
(99 after END), (3) the width checks' ticks (skip pin at T+31, jmp pin at
T+47). python3 probe_timing.py SIGNAL.txt"""
import asyncio
import collections
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "kit"))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
import rxcommon                                  # noqa: E402
from pemu.bench import ModelBench               # noqa: E402
from pemu import assemble_file                  # noqa: E402
import run_receive                              # noqa: E402

prog = assemble_file(os.path.join(HERE, "hexpair_rx.pasm"))
L = prog.labels
src = {i: t for i, (_, t) in enumerate(prog.lines)}


class Probe:
    def __init__(self, bench):
        self.b, self.n, self.prev_pc = bench, 0, None
        self.trace = []

    def step(self, wires):
        e = self.b.core.engines[0]
        self.trace.append((self.n, e.pc, e.delay))
        self.n += 1


async def main(path):
    samples = run_receive.read_signal(path)
    A = rxcommon.load(os.path.join(HERE, "handin.py"), "handin")
    b = ModelBench()
    p = b.monitor(Probe(b))
    pb = rxcommon.Playback(samples, 1 << 16).attach(b)
    await A.setup(b)
    start = b.cycles
    pb.start()
    await b.run(2000 + len(samples) + 300)
    # rises in bench clocks: sample i is driven at clock start + 2000 + i (+1 for the step order)
    tr = p.trace
    # find wait completions: PC leaves segwait (2) to 3, or idle (6) to 7
    det = []
    for (c0, pc0, d0), (c1, pc1, d1) in zip(tr, tr[1:]):
        if (pc0, pc1) in ((L["segwait"], L["segwait"] + 1), (L["idle"], L["idle"] + 1)):
            det.append(c0)
    rises = [i for i in range(1, len(samples)) if samples[i] and not samples[i - 1]]
    print(f"{len(rises)} rises, {len(det)} wait completions")
    # segwait entries (PC becomes segwait not from trap)
    entries = [c1 for (c0, pc0, _), (c1, pc1, _) in zip(tr, tr[1:])
               if pc1 == L["segwait"] and pc0 not in (L["segwait"], L["trap"])]
    lat = collections.Counter()
    offs = collections.Counter()
    for i, d in enumerate(det):
        nxt = [e for e in entries if e > d]
        offs[(nxt[0] - d) if nxt else None] += 1
    # lateness: detection clock minus rise clock; constant part = pipeline
    for r, d in zip(rises, det):
        lat[d - (start + 2000 + r)] += 1
    print("detection - rise (clocks):", dict(lat))
    print("segwait start - detection:", dict(offs))
    tl = [c for (c, pc, dl) in tr if pc == L["tail31"] and dl == 0]
    print("tail31 hits - detection:", dict(collections.Counter(
        min((t - d for t in tl if t > d), default=None) for d in det)))


asyncio.run(main(sys.argv[1]))
