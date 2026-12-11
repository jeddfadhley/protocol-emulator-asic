"""Run the hand-in with 32 PHY models on MDIO (as TASK.md describes them) and
check: writes land in the right registers, reads return them on the wire,
and the STA never drives MDIO while a PHY may drive it (TA bit 2 and DATA
of a read frame, until 200 ns after the last data bit's rising edge).

    PYTHONPATH=sw python3 stranger/mdio/phytest.py
"""
import asyncio
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from pemu.bench import ModelBench   # noqa: E402
import handin                       # noqa: E402

DLY = 10   # 200 ns at 20 ns per clock


class Phys:
    def __init__(self, bench):
        self.b = bench
        self.regs = [[(p * 37 + r * 11) & 0xFFFF for r in range(32)] for p in range(32)]
        self.prev_mdc = 0
        self.bits = []          # sampled bits of the current frame (after PRE)
        self.ones = 0
        self.state = "pre"
        self.drive = []         # (clock, level or None) schedule
        self.low = 0
        self.n = 0
        self.busy_until = -1    # PHY may drive MDIO up to this clock
        self.errors = []
        self.reads = []

    def step(self, wires):
        self.n += 1
        mdc = (wires >> 8) & 1
        mdio = wires & 1
        oe = self.b.core.pin_oe & 1
        if oe and self.n <= self.busy_until:
            self.errors.append(f"STA drives MDIO at clock {self.n} during PHY's turn")
        while self.drive and self.drive[0][0] <= self.n:
            _, lvl = self.drive.pop(0)
            self.low = 1 if lvl == 0 else 0
        if mdc and not self.prev_mdc:
            self.rise(mdio)
        self.prev_mdc = mdc
        return self.low

    def rise(self, bit):
        if self.state == "pre":
            if bit:
                self.ones += 1
            else:
                if self.ones >= 32:
                    self.state, self.bits = "frame", [0]
                self.ones = 0
            return
        self.bits.append(bit)
        f = self.bits
        if len(f) == 14:
            op = f[2] << 1 | f[3]
            self.phy = int("".join(map(str, f[4:9])), 2)
            self.reg = int("".join(map(str, f[9:14])), 2)
            if op == 2:   # read: drive TA bit 2 (0) and 16 data bits
                v = self.regs[self.phy][self.reg]
                lv = [0] + [(v >> (15 - i)) & 1 for i in range(16)]
                # first TA bit's rising edge comes next; we drive from 200 ns after it
                self.pending = lv
                self.read_val = v
        if len(f) == 15 and f[2:4] == [1, 0]:
            if bit != 1:
                self.errors.append("TA bit 1 of read not released")
            self.drive_from = 0
        if f[2:4] == [1, 0] and 15 <= len(f) <= 31:
            idx = len(f) - 15
            self.drive.append((self.n + DLY, self.pending[idx]))
            self.busy_until = self.n + DLY + 30
        if len(f) == 32:
            if f[2:4] == [0, 1]:
                if f[14:16] != [1, 0]:
                    self.errors.append(f"write TA {f[14:16]}")
                self.regs[self.phy][self.reg] = int("".join(map(str, f[16:32])), 2)
            elif f[2:4] == [1, 0]:
                got = int("".join(map(str, f[16:32])), 2)
                self.reads.append((self.phy, self.reg, got, self.read_val))
                self.drive.append((self.n + DLY, None))   # release 200 ns after
                self.busy_until = self.n + DLY
            else:
                self.errors.append(f"bad OP {f[2:4]}")
            self.state, self.ones = "pre", 0


async def main():
    rng = random.Random(7)
    b = ModelBench()
    phys = b.gpio(Phys(b))
    shadow = [row[:] for row in phys.regs]
    await handin.setup(b)
    msgs = []
    for _ in range(200):
        if rng.random() < 0.5:
            msgs.append({"op": "read", "phy": rng.randrange(32), "reg": rng.randrange(32)})
        else:
            msgs.append({"op": "write", "phy": rng.randrange(32), "reg": rng.randrange(32),
                         "data": rng.randrange(65536)})
    want = []
    for m in msgs:
        await handin.send(b, m)
        if m["op"] == "write":
            shadow[m["phy"]][m["reg"]] = m["data"]
        else:
            want.append((m["phy"], m["reg"], shadow[m["phy"]][m["reg"]]))
    await handin.finish(b)
    await b.run(200)
    got = [(p, r, g) for p, r, g, _ in phys.reads]
    bad = [(w, g) for w, g in zip(want, got) if w != g]
    print(f"{len(msgs)} messages in {b.cycles} clocks; reads {len(got)}/{len(want)}; mismatches {len(bad)}")
    print("PHY registers match shadow:", phys.regs == shadow)
    for e in phys.errors[:10]:
        print("ERROR", e)
    ok = not phys.errors and not bad and len(got) == len(want) and phys.regs == shadow
    print("OK" if ok else "FAIL")


asyncio.run(main())
