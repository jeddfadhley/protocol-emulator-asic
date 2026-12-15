"""Receive round, programmer's runner: play YOUR signal into your hand-in on the model.

    python3 stranger/kit/run_receive.py <proto> SIGNAL.txt MSGS.json
                                        [--slow N] [--trace OUT.txt]

There is no signal generator here: you write the sender's signal yourself,
from TASK.md. SIGNAL.txt lists the changes of the signal, one line
"<clock> <value in hex>" each time the value changes, starting with clock 0
(its idle value) and with a last line that gives the total length; the value
has bit 16+k for ui_in[k] and bit k for uio[k]. Every bit TASK.md gives a
signal on must be in every value. One clock is one sample at the chip clock.

MSGS.json is a list of {"msg": <one message, as TASK.md defines it>,
"bits": <its payload bits, as TASK.md counts them>}: the messages your
signal carries.

The runner loads stranger/<proto>/handin.py and does exactly what the final
judge does with it: setup(bench); then the signal starts (after 2,000 idle
clocks) and plays while receive(bench, info) runs. It prints what receive()
returned, how many of your messages that got right, the host reads and
writes and their limits, and any rule broken (TASK.md, "Host").

--slow N adds N idle clocks before every host read and write, to stand in
for the chip's SPI host port (about 220 clocks per access; the model's
takes 1 to 3). The final judging reruns your hand-in on the RTL over SPI:
try --slow 220.
--trace writes every change of the chip's own pins (bits 0-7 uio, 8-14
uo_out[0..6], 16-23 ui_in as driven), as run lines "<clock> <hex>".
"""
import argparse
import asyncio
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(TOP, "sw"))
sys.path.insert(0, HERE)
import rxcommon                              # noqa: E402
from pemu.bench import ModelBench            # noqa: E402


class SlowBench(ModelBench):
    def __init__(self, pad):
        super().__init__()
        self.pad = pad

    async def write(self, addr, value):
        for _ in range(self.pad):
            self._cycle()
        await super().write(addr, value)

    async def read(self, addr, pop=True):
        for _ in range(self.pad):
            self._cycle()
        return await super().read(addr, pop)


class Recorder:
    def __init__(self, bench):
        self.bench, self.changes, self.last, self.n = bench, [], None, 0

    def step(self, wires):
        v = wires & 0xFFFF | (self.bench.ui_drive & 0xFF) << 16
        if v != self.last:
            self.changes.append((self.n, v))
            self.last = v
        self.n += 1


def read_signal(path):
    changes = []
    for ln in open(path):
        if ln.strip() and not ln.startswith("#"):
            c, v = ln.split()[:2]
            changes.append((int(c), int(v, 16)))
    if len(changes) < 2 or changes[0][0] != 0:
        sys.exit("SIGNAL.txt: needs a line for clock 0 and a last line at the total length")
    samples = []
    for (c0, v), (c1, _) in zip(changes, changes[1:]):
        if c1 <= c0:
            sys.exit(f"SIGNAL.txt: clock {c1} after {c0}")
        samples.extend([v] * (c1 - c0))
    return samples


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("proto")
    ap.add_argument("signal")
    ap.add_argument("msgs")
    ap.add_argument("--slow", type=int, default=0)
    ap.add_argument("--trace")
    a = ap.parse_args()
    items = json.load(open(a.msgs))
    msgs = [it["msg"] for it in items]
    w = sum(-(-int(it["bits"]) // 8) + 4 for it in items)
    samples = read_signal(a.signal)
    mask = 0
    for v in set(samples):
        mask |= v
    mask |= samples[0] | 0     # bits that are ever 1; a line that is always 0 is added below
    used = mask & rxcommon.USABLE_BITS
    if mask & ~rxcommon.USABLE_BITS:
        sys.exit(f"SIGNAL.txt uses bits {mask & ~rxcommon.USABLE_BITS:#x}: only bits 0-7, 16-19 and 23 carry a signal")
    if not used:
        sys.exit("SIGNAL.txt never sets any signal bit")
    A = rxcommon.load(os.path.join(TOP, "stranger", a.proto, "handin.py"), "handin")
    b = SlowBench(a.slow) if a.slow else ModelBench()
    rec = b.monitor(Recorder(b))
    got, rep = asyncio.run(rxcommon.run(b, samples, used, A, len(msgs),
                                        rxcommon.READS_PER_W * w + rxcommon.READS_EXTRA,
                                        rxcommon.WRITES_PER_W * w + rxcommon.WRITES_EXTRA, 1000))
    print("returned:", json.dumps(got))
    n = rxcommon.matched(got or [], msgs)
    print(f"{n} of {len(msgs)} of your messages right, in order"
          + ("" if got == msgs else "  (NOT the exact list)"))
    print(f"host reads {rep['reads']} (limit {rep['read_limit']}), "
          f"writes {rep['writes']} (limit {rep['write_limit']})")
    print(f"{b.cycles} clocks" + (f", host accesses slowed by {a.slow} clocks" if a.slow else ""))
    if a.trace:
        with open(a.trace, "w") as f:
            for c, v in rec.changes:
                f.write(f"{c} {v:06x}\n")
        print("trace:", a.trace)
    print("rules: " + ("OK" if not rep["problems"] else "BROKEN: " + "; ".join(rep["problems"])))
    return 0 if got == msgs and not rep["problems"] else 1


if __name__ == "__main__":
    sys.exit(main())
