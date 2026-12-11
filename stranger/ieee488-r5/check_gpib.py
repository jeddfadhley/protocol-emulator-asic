"""My own check (not the judge): run the hand-in on the model with a random
acceptor-handshake listener (TASK.md, 'The other side') and check the
recorded pins against TASK.md's rules.

    python3 stranger/ieee488/check_gpib.py [SEEDS] [MSGS_PER_SEED]
"""
import asyncio
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(TOP, "sw"))
sys.path.insert(0, os.path.join(TOP, "stranger", "kit"))
import r5common                      # noqa: E402
from pemu.bench import ModelBench    # noqa: E402


class Listener:
    """The listeners' combined AH: on DAV true NRFD true in 1-5 clocks, NDAC
    false after 25-400 clocks (0.5-8 us); on DAV false NDAC true in 1-5
    clocks, NRFD false after 15-2500 clocks (0.3-50 us)."""

    def __init__(self, rng):
        self.r = rng
        self.nrfd_low, self.ndac_low = False, True
        self.dav_prev, self.ev, self.n = 1, [], 0

    def step(self, wires):
        self.n += 1
        dav = wires >> 2 & 1
        if dav != self.dav_prev:
            r = self.r
            if dav == 0:
                self.ev = [(self.n + r.randint(1, 5), "nrfd", True),
                           (self.n + r.choice([25, 400, r.randint(25, 400)]), "ndac", False)]
            else:
                self.ev = [(self.n + r.randint(1, 5), "ndac", True),
                           (self.n + r.choice([15, r.randint(15, 60), r.randint(15, 2500)]), "nrfd", False)]
            self.dav_prev = dav
        for e in [e for e in self.ev if e[0] <= self.n]:
            setattr(self, e[1] + "_low", e[2])
            self.ev.remove(e)
        return int(self.nrfd_low) | int(self.ndac_low) << 1


class Recorder:
    def __init__(self):
        self.ch, self.last, self.n = [], None, 0

    def step(self, w):
        v = w & 0xFFFF
        if v != self.last:
            self.ch.append((self.n, v))
            self.last = v
        self.n += 1


class Hidden:
    MAX_CLOCKS, TAIL_CLOCKS = 500_000_000, 1000

    def __init__(self, lst):
        self.lst = lst

    def payload_bits(self, m):
        return 8 * (len(m["cmd"]) + len(m["data"])) + 1

    def peers(self, b):
        b.gpio(self.lst)


def gen(rng, n):
    named = [0x01, 0x04, 0x05, 0x08, 0x09, 0x11, 0x14, 0x15, 0x18, 0x19]
    out = []
    for _ in range(n):
        nc, nd = rng.randint(0, 8), rng.choice([rng.randint(0, 96), rng.randint(0, 3), 96])
        if nc + nd == 0:
            nc = 1
        cmd = [rng.choice([rng.randint(0x20, 0x3F), rng.randint(0x40, 0x5F), rng.randint(0x60, 0x7F),
                           rng.choice(named), 0x3F, 0x5F, 0x00, 0x7F]) for _ in range(nc)]
        data = [rng.choice([rng.randint(0, 255), 0, 255]) for _ in range(nd)]
        out.append({"cmd": cmd, "data": data, "end": bool(data) and rng.random() < 0.6})
    return out


def check(ch, msgs):
    """Pin bits: 0 NRFD, 1 NDAC, 2 DAV, 3 EOI, 4 ATN, 5-12 DIO1-8 (low = true)."""
    errs = []

    def lines(v):                        # EOI, ATN, DIO1-8
        return (v >> 3) & 0x3FF
    if ch[0][0] != 0 or (ch[0][1] >> 2) & 7 != 7:
        errs.append("DAV/EOI/ATN not all false at clock 0")
    last_change, prev_l, prev = 0, lines(ch[0][1]), ch[0][1]
    dav_true, got, atn_released, t1min = False, [], True, 10 ** 9
    for t, v in ch[1:]:
        if lines(v) != prev_l:
            if dav_true:
                errs.append(f"{t}: DIO/ATN/EOI change while DAV true")
            if not (v >> 3 & 1) and not (v >> 4 & 1):
                errs.append(f"{t}: EOI and ATN both true")
            last_change, prev_l = t, lines(v)
        d0, d1 = prev >> 2 & 1, v >> 2 & 1
        if d0 and not d1:                # DAV goes true at clock t
            t1min = min(t1min, t - last_change)
            if t - last_change < 100:
                errs.append(f"{t}: T1 only {t - last_change} clocks")
            if not (v & 1):
                errs.append(f"{t}: DAV true while NRFD true")
            atn, eoi, byte = 1 - (v >> 4 & 1), 1 - (v >> 3 & 1), (~v >> 5) & 0xFF
            if atn and byte & 0x80:
                errs.append(f"{t}: DIO8 true with ATN true")
            got.append((atn, eoi, byte, atn_released))
            atn_released, dav_true = False, True
        elif not d0 and d1:              # DAV goes false at clock t
            if not (v >> 1 & 1):
                errs.append(f"{t}: DAV false while NDAC true")
            dav_true = False
        if v >> 4 & 1:
            atn_released = True
        prev = v
    if (prev >> 2) & 7 != 7:
        errs.append("DAV/EOI/ATN not all false at the end")
    exp = [(1, 0, c) for m in msgs for c in m["cmd"]]
    exp = []
    for m in msgs:
        exp += [(1, 0, c) for c in m["cmd"]]
        exp += [(0, int(m["end"] and i == len(m["data"]) - 1), d) for i, d in enumerate(m["data"])]
    if [g[:3] for g in got] != exp:
        errs.append(f"bytes differ: {len(got)} on the wire, {len(exp)} expected")
        for k, (a, b) in enumerate(zip(got, exp)):
            if a[:3] != b:
                errs.append(f"first difference at byte {k}: {a[:3]} vs {b}")
                break
    else:                                # ATN false between messages
        k = 0
        for j, m in enumerate(msgs):
            if j and m["cmd"] and not got[k][3]:
                errs.append(f"message {j}: ATN stayed true from the previous message")
            k += len(m["cmd"]) + len(m["data"])
    return errs, t1min, len(got)


def run(seed, n):
    rng = random.Random(seed)
    msgs = gen(rng, n)
    if seed == 0:
        msgs = [{"cmd": [63, 69, 39, 127], "data": [72, 105, 10], "end": True},
                {"cmd": [], "data": [1], "end": True},
                {"cmd": [0x3F], "data": [], "end": False},
                {"cmd": [0x5F], "data": [], "end": False},
                {"cmd": [], "data": [0xFF, 0], "end": False},
                {"cmd": [0x20, 0x40], "data": [0x55], "end": True}] + msgs
    lst = Listener(rng)
    A = r5common.load(os.path.join(HERE, "handin.py"), "handin")
    b = ModelBench()
    rec = b.monitor(Recorder())
    probs, log = asyncio.run(r5common.run(b, Hidden(lst), A, msgs))
    errs, t1, nb = check(rec.ch, msgs)
    slack = min(lim - used for _, used, lim in log if lim is not None)
    print(f"seed {seed}: {len(msgs)} msgs, {nb} bytes, {b.cycles} clocks, min T1 {t1} clocks, "
          f"host rule {probs or 'OK'} (min spare words {slack}), {len(errs)} errors")
    for e in errs[:10]:
        print("   ", e)
    return not errs and not probs


if __name__ == "__main__":
    seeds = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 20
    ok = all([run(s, n) for s in range(seeds)])
    print("ALL OK" if ok else "FAIL")
    sys.exit(0 if ok else 1)
