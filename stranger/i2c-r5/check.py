"""Self-check for the I2C hand-in: run it on the model with a target model
(ACK as TASK.md describes), then decode and check timing from TASK.md.

    python3 stranger/i2c/check.py [seed] [count]   (run from the repo root)
"""
import asyncio
import json
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(TOP, "sw"))
sys.path.insert(0, os.path.join(TOP, "stranger", "kit"))
import r5common                                     # noqa: E402
from pemu.bench import ModelBench                   # noqa: E402

SCL, SDA = 0, 1
US = 50  # clocks per microsecond


class Target:
    """Pulls SDA low 300 ns after the SCL fall ending bit 8 of each byte,
    releases it 300 ns after the fall ending bit 9. Never stretches SCL."""

    def __init__(self):
        self.prev = None
        self.bits = 0
        self.inxfer = False
        self.pending = []   # (clock, level-low?)
        self.low = False
        self.n = 0

    def step(self, wires):
        scl, sda = wires >> SCL & 1, wires >> SDA & 1
        if self.prev is not None:
            pscl, psda = self.prev
            if pscl and scl and psda and not sda and not self.low:
                self.inxfer, self.bits = True, -1         # START (its first SCL fall ends no bit)
            elif pscl and scl and not psda and sda:
                self.inxfer = False                       # STOP
            elif pscl and not scl and self.inxfer:        # SCL falling
                self.bits += 1
                if self.bits == 8:
                    self.pending.append((self.n + 15, True))
                elif self.bits == 9:
                    self.pending.append((self.n + 15, False))
                    self.bits = 0
        for t, v in list(self.pending):
            if t == self.n:
                self.low = v
                self.pending.remove((t, v))
        self.prev = (scl, sda)
        self.n += 1
        return (1 << SDA) if self.low else 0


class Rec:
    def __init__(self):
        self.s = []

    def step(self, wires):
        self.s.append((wires >> SCL & 1, wires >> SDA & 1))


class H:
    MAX_CLOCKS = 4_000_000
    TAIL_CLOCKS = 20_000

    def __init__(self, msgs):
        self.msgs = msgs

    def payload_bits(self, msg):
        return 7 + 8 * len(msg["data"])

    def peers(self, bench):
        bench.gpio(Target())


def decode(s, msgs):
    errs = []
    n = len(s)
    out = []           # list of (addr, rw, data, acks)
    cur = None
    rises, falls = [], []
    last_start = last_stop = None
    bit_rises = []     # rising edges that clock a bit
    in_x = False
    for k in range(1, n):
        (pc, pd), (c, d) = s[k - 1], s[k]
        if pc and not c:
            falls.append(k)
        if not pc and c:
            rises.append(k)
            if d != pd:
                errs.append(f"{k}: SDA changes on the clock SCL rises")
            if not in_x:
                errs.append(f"{k}: SCL pulse outside START..STOP")
            else:
                cur["bits"].append((k, d))
        if pc and c and pd != d:
            if not d:   # START
                if in_x:
                    errs.append(f"{k}: repeated START")
                if last_stop is not None and k - last_stop < 4.7 * US:
                    errs.append(f"{k}: tBUF {(k - last_stop) / US} us")
                in_x = True
                last_start = k
                cur = {"start": k, "bits": [], "rises": [], "falls": []}
            else:       # STOP
                if not in_x:
                    errs.append(f"{k}: STOP outside transfer")
                else:
                    in_x = False
                    last_stop = k
                    cur["stop"] = k
                    out.append(cur)
                    cur = None
        if in_x:
            if pc and not c:
                cur["falls"].append(k)
            if not pc and c:
                cur["rises"].append(k)
    if in_x:
        errs.append("transfer never stopped")
    if s[0] != (1, 1) or s[-1] != (1, 1):
        errs.append("lines not idle at start/end")
    # idle in the last 20000 clocks
    if any(v != (1, 1) for v in s[-20000:]):
        errs.append("activity in the last 20000 clocks")
    if len(out) != len(msgs):
        errs.append(f"{len(out)} transfers for {len(msgs)} messages")
    for i, (t, m) in enumerate(zip(out, msgs)):
        bits = [b for _, b in t["bits"]]
        # last rise is the one before STOP: not a bit
        nb = len(bits)
        want = 9 * (1 + len(m["data"]))
        if nb != want + 1:
            errs.append(f"msg {i}: {nb} SCL rises, want {want + 1}")
            continue
        bytes_ = []
        for j in range(0, want, 9):
            v = 0
            for b in bits[j:j + 8]:
                v = v << 1 | b
            bytes_.append(v)
            if bits[j + 8] != 0:
                errs.append(f"msg {i}: byte {j // 9} NACK")
        if bytes_[0] != (m["addr"] << 1) or bytes_[1:] != list(m["data"]):
            errs.append(f"msg {i}: decoded {bytes_} want {[m['addr'] << 1] + m['data']}")
        # timing
        r, f = t["rises"], t["falls"]
        for a, b in zip(r, r[1:]):
            if b - a < 500:
                errs.append(f"msg {i}: rise-rise {b - a}")
        for a, b in zip(f, f[1:]):
            if b - a < 500:
                errs.append(f"msg {i}: fall-fall {b - a}")
        for a in f:   # tLOW: fall to next rise
            nr = [x for x in r if x > a]
            if nr and nr[0] - a < 235:
                errs.append(f"msg {i}: tLOW {nr[0] - a}")
        for a in r[:-1]:
            nf = [x for x in f if x > a]
            if nf and nf[0] - a < 200:
                errs.append(f"msg {i}: tHIGH {nf[0] - a}")
        if f[0] - t["start"] < 200:
            errs.append(f"msg {i}: tHD;STA {f[0] - t['start']}")
        if t["stop"] - r[-1] < 200:
            errs.append(f"msg {i}: tSU;STO {t['stop'] - r[-1]}")
        # SDA changes in low periods
        for a in f:
            nr = [x for x in r if x > a]
            end = nr[0] if nr else t["stop"]
            last = None
            for k in range(a, end + 1):
                if s[k][1] != s[k - 1][1]:
                    if k == end and k in r:
                        continue  # already flagged above
                    last = k
                    if end in r and r.index(end) < len(r) - 1 and k - a > 3.45 * US:
                        errs.append(f"msg {i}: tVD;DAT {(k - a) / US} us at {k}")
            if last is not None and end in r and end - last < 12.5:
                errs.append(f"msg {i}: tSU;DAT {(end - last) * 20} ns")
        # SDA must not change while SCL high, except START/STOP
        for k in range(t["start"] + 1, t["stop"]):
            if s[k - 1][0] and s[k][0] and s[k][1] != s[k - 1][1]:
                errs.append(f"msg {i}: SDA change while SCL high at {k}")
        t["period"] = (r[-1] - r[0]) / (len(r) - 1) if len(r) > 1 else 0
    return out, errs


def main():
    seed = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    count = int(sys.argv[2]) if len(sys.argv) > 2 else 14
    rng = random.Random(seed)
    msgs = []
    for k in range(count):
        n = rng.choice([0, 1, 2, 64, rng.randint(0, 64), rng.randint(0, 64)])
        msgs.append({"addr": rng.randint(0x08, 0x77), "data": [rng.randint(0, 255) for _ in range(n)]})
    if len(sys.argv) > 3:
        msgs = json.load(open(sys.argv[3]))
    A = r5common.load(os.path.join(HERE, "handin.py"), "handin")
    b = ModelBench()
    rec = b.monitor(Rec())
    h = H(msgs)
    problems, log = asyncio.run(r5common.run(b, h, A, msgs))
    out, errs = decode(rec.s, msgs)
    periods = [t.get("period", 0) for t in out]
    print(f"seed {seed}: {len(msgs)} msgs, {sum(len(m['data']) for m in msgs)} bytes, "
          f"{b.cycles} clocks, host problems {problems}, max words {[(u, l) for _, u, l in log][:3]}...")
    print(f"  mean SCL period {sum(periods) / max(1, len(periods)) / US:.3f} us")
    for e in errs[:20]:
        print("  ERR", e)
    print("  OK" if not errs and not problems else f"  {len(errs)} errors")
    return 1 if errs or problems else 0


if __name__ == "__main__":
    sys.exit(main())
