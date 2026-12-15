"""Programmer's runner (transmit): run your hand-in on the model, record the pins.
(Round 5's run_handin.py; the judged capture starts when setup() returns.)

    python3 stranger/kit/run_tx.py <proto> MSGS.json [--trace OUT.txt]
                                       [--tail N] [--max N]

MSGS.json is a list of {"msg": <one message, as TASK.md defines it>,
"bits": <its payload bits, as TASK.md counts them>}. The runner loads
stranger/<proto>/handin.py and does exactly what the final judge does with
it: setup(bench), send(bench, msg) for each message, finish(bench) if you
define it, then --tail idle clocks (default 100,000, as the judge). It applies the same
host-word rule (TASK.md, "Host"): it prints the host writes each send() used
and its limit, and any rule broken.

--trace writes every pin change: one line "<clock> <value in hex>" each
time the 24-bit pin value changes (bits 0-7 uio, 8-14 uo_out[0..6],
16-23 ui_in as devices drive it), starting at clock 0. One clock is one
sample at the chip clock TASK.md gives. Nothing here decodes the protocol:
checking the waveform is up to you.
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
import txcommon as r5common                              # noqa: E402
from pemu.bench import ModelBench            # noqa: E402


class Recorder:
    def __init__(self, bench):
        self.bench, self.changes, self.last, self.n = bench, [], None, 0

    def step(self, wires):
        v = wires & 0xFFFF | (self.bench.ui_drive & 0xFF) << 16
        if v != self.last:
            self.changes.append((self.n, v))
            self.last = v
        self.n += 1


class _Msgs:
    """Stands in for the hidden test: payload bits in message order."""

    def __init__(self, bits, max_clocks, tail):
        self._bits, self.MAX_CLOCKS, self.TAIL_CLOCKS = iter(bits), max_clocks, tail

    def payload_bits(self, msg):
        return next(self._bits)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("proto")
    ap.add_argument("msgs")
    ap.add_argument("--trace")
    ap.add_argument("--tail", type=int, default=100_000)
    ap.add_argument("--max", type=int, default=16_000_000)
    a = ap.parse_args()
    items = json.load(open(a.msgs))
    msgs = [it["msg"] for it in items]
    H = _Msgs([int(it["bits"]) for it in items], a.max, a.tail)
    A = r5common.load(os.path.join(TOP, "stranger", a.proto, "handin.py"), "handin")
    b = ModelBench()
    rec = b.monitor(Recorder(b))
    problems, log = asyncio.run(r5common.run(b, H, A, msgs))
    for phase, used, limit in log:
        print(f"{phase}: {used} host writes (limit {limit})")
    print(f"{b.cycles} clocks, {len(rec.changes)} pin changes; setup() returned at clock "
          f"{r5common.run.setup_end} (the judged capture starts there)")
    if a.trace:
        with open(a.trace, "w") as f:
            for n, v in rec.changes:
                f.write(f"{n} {v:06x}\n")
        print("trace:", a.trace)
    print("host rule: " + ("OK" if not problems else "BROKEN: " + "; ".join(problems)))
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
