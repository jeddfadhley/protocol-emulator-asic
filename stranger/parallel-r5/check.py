"""Self-check: run the hand-in with a printer model attached, then decode the
recorded pins against TASK.md's rules (my own decoder, written from TASK.md).

    python3 stranger/parallel/check.py [seed] [n_msgs]
"""
import asyncio
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(TOP, "sw"))
sys.path.insert(0, os.path.join(TOP, "stranger", "kit"))
import r5common                     # noqa: E402
from pemu.bench import ModelBench   # noqa: E402

US = 50  # clocks per microsecond


class Printer:
    """TASK.md's printer: Busy up ~100 ns after nStrobe falls (only if idle);
    after nStrobe rises, process 0.5-20 us, nAck low 5 us, Busy low 0.5 us
    after nAck returns high."""

    def __init__(self, rng):
        self.rng, self.t = rng, 0
        self.busy, self.nack = 0, 1
        self.prev = 1
        self.events = []  # (time, action)
        self.state = "idle"

    def tick(self, wires):
        s = (wires >> 8) & 1
        if self.prev == 1 and s == 0 and self.state == "idle":
            self.state = "strobed"
            self.events.append((self.t + 5, "busy1"))
        if self.prev == 0 and s == 1 and self.state == "strobed":
            self.state = "proc"
            p = self.rng.randint(25, 20 * US)
            self.events.append((self.t + p, "ack0"))
            self.events.append((self.t + p + 5 * US, "ack1"))
            self.events.append((self.t + p + 5 * US + 25, "busy0"))
        self.prev = s
        keep = []
        for when, a in self.events:
            if when <= self.t:
                if a == "busy1":
                    self.busy = 1
                elif a == "ack0":
                    self.nack = 0
                elif a == "ack1":
                    self.nack = 1
                elif a == "busy0":
                    self.busy = 0
                    self.state = "idle"
            else:
                keep.append((when, a))
        self.events = keep
        self.t += 1


class Pin:
    def __init__(self, p, which):
        self.p, self.which = p, which

    def step(self, wires):
        if self.which == 0:
            self.p.tick(wires)
            return self.p.busy
        return self.p.nack


class Rec:
    def __init__(self, bench):
        self.bench, self.samples = bench, []

    def step(self, wires):
        self.samples.append(wires & 0xFFFF | (self.bench.ui_drive & 0xFF) << 16)


class H:
    MAX_CLOCKS = 50_000_000
    TAIL_CLOCKS = 10_000

    def __init__(self, rng):
        self.rng = rng

    def payload_bits(self, msg):
        return 8 * len(msg)

    def peers(self, bench):
        p = Printer(self.rng)
        bench.ui(Pin(p, 0), 0)
        bench.ui(Pin(p, 1), 1)


def decode(samples):
    """Return (bytes, problems) per TASK.md."""
    out, probs = [], []
    data = lambda v: v & 0xFF
    stb = lambda v: (v >> 8) & 1
    busy = lambda v: (v >> 16) & 1
    last_dchange = 0
    fall = None
    last_rise = None
    for i in range(1, len(samples)):
        a, b = samples[i - 1], samples[i]
        if i > 1 and data(a) != data(b):
            if fall is not None:
                probs.append(f"{i}: data changed while nStrobe low")
            if last_rise is not None and i - last_rise < 38:
                probs.append(f"{i}: hold {i - last_rise} clocks")
            last_dchange = i
        if stb(a) == 1 and stb(b) == 0:
            if i - last_dchange < 38:
                probs.append(f"{i}: setup {i - last_dchange} clocks")
            if busy(a) or busy(b):
                probs.append(f"{i}: strobe while Busy high")
            fall = i
            out.append(data(b))
        if stb(a) == 0 and stb(b) == 1 and fall is not None:
            w = i - fall
            if w < 38 or w > 500 * US:
                probs.append(f"{i}: strobe width {w}")
            fall, last_rise = None, i
    if fall is not None:
        probs.append("trace ends with nStrobe low")
    if last_rise is not None:
        if len(samples) - last_rise < 38:
            probs.append("last hold incomplete")
    if stb(samples[-1]) != 1:
        probs.append("nStrobe not idle high at end")
    return out, probs


def main():
    seed = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    nm = int(sys.argv[2]) if len(sys.argv) > 2 else 8
    rng = random.Random(seed)
    msgs = []
    for _ in range(nm):
        n = rng.choice([1, 2, rng.randint(1, 40), 40])
        m = [rng.randrange(256) for _ in range(n)]
        if rng.random() < 0.3:
            m = [m[0]] * n  # repeated bytes
        msgs.append(m)
    A = r5common.load(os.path.join(HERE, "handin.py"), "handin")
    b = ModelBench()
    rec = b.monitor(Rec(b))
    h = H(rng)
    problems, log = asyncio.run(r5common.run(b, h, A, msgs))
    for ph, used, lim in log:
        if lim is not None and used > lim:
            print("OVER", ph, used, lim)
    got, probs = decode(rec.samples)
    want = [x for m in msgs for x in m]
    ok = got == want and not probs and not problems
    print(f"seed {seed}: {len(want)} bytes, {b.cycles} clocks, host {problems or 'OK'}, "
          f"bytes {'match' if got == want else 'MISMATCH'}, timing {probs[:5] or 'OK'}",
          "PASS" if ok else "FAIL")
    # first-strobe stats
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
