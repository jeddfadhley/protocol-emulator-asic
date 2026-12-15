"""My own checker (not the judge): runs handin.py on the model with a SW-DP
target attached, records SWCLK, SWDIO wire, chip OE/OUT and target drive on
every clock, decodes the transfers and checks TASK.md's timing limits.

    python3 stranger/swd/check_swd.py [N_RANDOM] [SEED]
"""
import asyncio
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(TOP, "sw"))
sys.path.insert(0, os.path.join(TOP, "stranger", "kit"))
import r5common                              # noqa: E402
from pemu.bench import ModelBench            # noqa: E402

SWDIO, SWCLK = 0, 8
DPIDR = 0x2BA01477


class Target:
    """SW-DP model: samples on SWCLK rising edges, drives right after them."""

    def __init__(self):
        self.prev_clk = 0
        self.ones = 0
        self.locked = True          # needs a line reset after power-on
        self.need_dpidr = False
        self.state = "idle"
        self.drive = None           # None = released, else 0/1
        self.log = []               # accepted transfers
        self.events = []            # problems seen by the target
        self.regs = {("dp", 4): 0, ("dp", 8): 0}
        self.ap = {}
        self.posted = 0
        self.edge = 0
        self.fault = False

    def step(self, wires):
        clk = (wires >> SWCLK) & 1
        rise = clk and not self.prev_clk
        self.prev_clk = clk
        if rise:
            self.on_rise((wires >> SWDIO) & 1)
        if self.drive is None:
            return (0, 0)
        return (0, 1) if self.drive else (1, 0)

    def on_rise(self, b):
        self.ones = self.ones + 1 if b else 0
        if self.ones >= 50:
            self.state, self.locked, self.need_dpidr, self.drive = "reset", False, True, None
            if self.ones == 50:
                self.log.append(("linereset",))
            return
        s = self.state
        if s == "reset":
            if b == 0:
                self.state = "idle"
            return
        if s == "idle":
            if b == 1:
                self.state, self.req, self.edge = "req", [1], 1
            return
        self.edge += 1
        e = self.edge
        if s == "req":
            self.req.append(b)
            if e == 8:
                st, apndp, rnw, a2, a3, par, stop, park = self.req
                ok = (apndp + rnw + a2 + a3 + par) % 2 == 0 and stop == 0 and park == 1
                if not ok:
                    if not self.locked and 0 in self.req:   # all ones = a line reset starting
                        self.events.append(f"bad request {self.req}")
                    self.state, self.locked = "dead", True
                    return
                if self.locked or (self.need_dpidr and not (apndp == 0 and rnw == 1 and a2 == 0 and a3 == 0)):
                    self.events.append(f"request while locked {self.req}")
                    self.state = "dead"
                    return
                self.cur = (apndp, rnw, (a3 << 3) | (a2 << 2))
                self.state = "turn"
            return
        if s == "turn":                 # edge 9: start ACK = OK (1,0,0)
            ack = 0b010 if self.fault else 0b001
            self.ackbits = [(ack >> i) & 1 for i in range(3)]
            self.drive = self.ackbits[0]
            self.state = "ack"
            return
        if s == "ack":
            if e in (10, 11):
                self.drive = self.ackbits[e - 9]
                return
            apndp, rnw, a = self.cur
            if e == 12 and rnw:
                v = self.read(apndp, a)
                self.rd = [(v >> i) & 1 for i in range(32)] + [bin(v).count("1") & 1]
                self.rdv = v
                self.drive = self.rd[0]
                self.state = "rdata"
            elif e == 12:
                self.drive = None
                self.state, self.wd = "wturn", []
            return
        if s == "rdata":
            if e <= 44:
                self.drive = self.rd[e - 12]
            elif e == 45:
                self.drive = None
            elif e == 46:
                self.log.append(("read", self.cur[0], self.cur[2], self.rdv))
                self.need_dpidr = False
                self.state = "idle"
            return
        if s == "wturn":                # edge 13
            self.state = "wdata"
            return
        if s == "wdata":
            self.wd.append(b)
            if e == 46:
                d = sum(bit << i for i, bit in enumerate(self.wd[:32]))
                if bin(d).count("1") % 2 != self.wd[32]:
                    self.events.append(f"bad write parity {self.wd}")
                    self.fault = True
                self.log.append(("write", self.cur[0], self.cur[2], d))
                self.write(self.cur[0], self.cur[2], d)
                self.state = "idle"
            return

    def read(self, apndp, a):
        if apndp:
            v, self.posted = self.posted, self.ap.get(a, 0)
            return v
        return {0: DPIDR, 4: self.regs[("dp", 4)], 8: 0, 12: self.posted}[a]

    def write(self, apndp, a, d):
        if apndp:
            self.ap[a] = d
        elif a in (4, 8):
            self.regs[("dp", a)] = d


class Rec:
    def __init__(self, bench, tgt):
        self.b, self.t, self.s = bench, tgt, []

    def step(self, wires):
        c = self.b.core
        self.s.append(((wires >> SWCLK) & 1, (wires >> SWDIO) & 1, (c.pin_oe >> SWDIO) & 1,
                       (c.pin_out >> SWDIO) & 1, self.t.drive))


class H:
    MAX_CLOCKS, TAIL_CLOCKS = 4_000_000, 1000

    def __init__(self, msgs):
        self.bits = {id(m): {"reset": 1, "read": 4, "write": 36}[m["op"]] for m in msgs}

    def payload_bits(self, m):
        return self.bits[id(m)]


def check(samples, msgs):
    probs = []
    clk = [s[0] for s in samples]
    rises = [i for i in range(1, len(clk)) if clk[i] and not clk[i - 1]]
    falls = [i for i in range(1, len(clk)) if not clk[i] and clk[i - 1]]
    edges = sorted([(i, 1) for i in rises] + [(i, 0) for i in falls])
    for (a, _), (b, _) in zip(edges, edges[1:]):
        if b - a < 25:
            probs.append(f"phase {a}..{b} only {b - a} clocks")
    for i, s in enumerate(samples):
        if s[2] and s[4] is not None:
            probs.append(f"contention at clock {i}")
            break

    def next_fall(r):
        return next(f for f in falls if f > r)

    def host_bit(k):                   # rising edge index k (into rises), host-driven
        r = rises[k]
        f = next_fall(r)
        seg = samples[r - 1:f]
        if any(not s[2] for s in seg) or len({s[1] for s in seg}) != 1:
            probs.append(f"host bit at rise {r} not steady/driven")
        return samples[r][1]

    def no_low(r0, r1):                # from rise index r0 to the falling edge after rise r1
        for s in samples[rises[r0]:next_fall(rises[r1]) + 1]:
            if s[2] and not s[3]:
                probs.append(f"host pulls low in turnaround near {rises[r0]}")
                return

    k = 0
    got = []
    idle_after = None
    while k < len(rises):
        b = host_bit(k)
        if b == 0:
            if idle_after is not None:
                idle_after += 1
            k += 1
            continue
        # a 1: line reset or start
        run = 0
        while k + run < len(rises) and samples[rises[k + run]][1] == 1 and samples[rises[k + run]][2]:
            run += 1
        if idle_after is not None and idle_after < 8:
            probs.append(f"only {idle_after} idle cycles before rise {rises[k]}")
        if run >= 50:
            for j in range(k, k + run):
                host_bit(j)
            got.append({"op": "reset"})
            k += run
            idle_after = 0
            # line reset needs >= 2 idle; counted as idle_after; check at next
            continue
        req = [host_bit(k + j) for j in range(8)]
        st, apndp, rnw, a2, a3, par, stop, park = req
        if (apndp + rnw + a2 + a3 + par) % 2 or stop or not park:
            probs.append(f"bad request at {rises[k]}: {req}")
        addr = a2 * 4 + a3 * 8
        no_low(k + 7, k + 8)            # edge 8 to edge 9
        if rnw:
            no_low(k + 45, k + 45)      # edge 46
            data = sum(samples[rises[k + 11 + i]][1] << i for i in range(32))
            got.append({"op": "read", "ap": apndp, "addr": addr})
        else:
            no_low(k + 12, k + 12)      # edge 13
            bits = [host_bit(k + 13 + i) for i in range(33)]
            d = sum(x << i for i, x in enumerate(bits[:32]))
            if bin(d).count("1") % 2 != bits[32]:
                probs.append(f"bad data parity at {rises[k]}")
            got.append({"op": "write", "ap": apndp, "addr": addr, "data": d})
        k += 46
        idle_after = 0
    if idle_after is not None and idle_after < 8:
        probs.append(f"only {idle_after} idle cycles at the end")
    if got != msgs:
        probs.append("decoded messages differ")
        for i, (g, m) in enumerate(zip(got, msgs)):
            if g != m:
                probs.append(f"  #{i}: got {g} want {m}")
                break
        if len(got) != len(msgs):
            probs.append(f"  {len(got)} decoded, {len(msgs)} sent")
    return probs, len(rises)


def make_msgs(n, rng):
    msgs = [{"op": "reset"}, {"op": "read", "ap": 0, "addr": 0}]
    while len(msgs) < n:
        r = rng.random()
        if r < 0.08:
            msgs += [{"op": "reset"}, {"op": "read", "ap": 0, "addr": 0}]
        elif r < 0.5:
            msgs.append({"op": "read", "ap": rng.randint(0, 1), "addr": rng.choice([0, 4, 8, 12])})
        else:
            ap = rng.randint(0, 1)
            addr = rng.choice([4, 8] if not ap else [0, 4, 8, 12])
            msgs.append({"op": "write", "ap": ap, "addr": addr,
                         "data": rng.choice([0, 0xFFFFFFFF, rng.getrandbits(32)])})
    return msgs


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    msgs = make_msgs(n, random.Random(seed))
    A = r5common.load(os.path.join(HERE, "handin.py"), "handin")
    b = ModelBench()
    tgt = b.gpio(Target())
    rec = b.monitor(Rec(b, tgt))
    problems, log = asyncio.run(r5common.run(b, H(msgs), A, msgs))
    probs, nrise = check(rec.s, msgs)
    tl = [e for e in tgt.log if e[0] != "linereset"]
    want = [m for m in msgs if m["op"] != "reset"]
    tprob = list(tgt.events)
    if len(tl) != len(want) or any((e[0], e[1], e[2]) != (m["op"], m["ap"], m["addr"])
                                   or (e[0] == "write" and e[3] != m["data"]) for e, m in zip(tl, want)):
        tprob.append(f"target accepted {len(tl)} transfers, wanted {len(want)} / mismatch")
    maxw = max((u - lim for _, u, lim in log if lim is not None), default=None)
    print(f"seed {seed}: {len(msgs)} msgs, {b.cycles} clocks, {nrise} rising edges, "
          f"host words max (used-limit) {maxw}")
    for p in problems + probs + tprob:
        print("PROBLEM:", p)
    if not (problems or probs or tprob):
        print("OK")
    return 1 if problems or probs or tprob else 0


if __name__ == "__main__":
    sys.exit(main())
