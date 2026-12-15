"""My own checker (not the judge): runs handin.py like run_handin.py does,
with a 1-Wire slave model attached that answers resets with a presence
pulse, then decodes the line (uio pin 0) and checks TASK.md's limits.

    python3 stranger/onewire_link/check.py [seed] [nruns]
"""
import asyncio
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(TOP, "sw"))
sys.path.insert(0, os.path.join(TOP, "stranger", "kit"))
import r5common                              # noqa: E402
from pemu.bench import ModelBench            # noqa: E402

CLK_US = 50  # clocks per microsecond


class Slave:
    """After >= 400 us low then release: wait 30 us, pull low 120 us."""

    def __init__(self):
        self.low_run, self.prev, self.t, self.state = 0, 1, 0, "idle"

    def step(self, wires):
        line = wires & 1
        if self.state == "idle":
            if line == 0:
                self.low_run += 1
            else:
                if self.prev == 0 and self.low_run >= 400 * CLK_US:
                    self.state, self.t = "wait", 0
                self.low_run = 0
        elif self.state == "wait":
            self.t += 1
            if self.t >= 30 * CLK_US:
                self.state, self.t = "pull", 0
        elif self.state == "pull":
            self.t += 1
            if self.t >= 120 * CLK_US:
                self.state, self.low_run = "idle", 0
        self.prev = line
        return 1 if self.state == "pull" else 0


class Rec:
    def __init__(self, bench):
        self.bench, self.line, self.master = bench, [], []

    def step(self, wires):
        self.line.append(wires & 1)
        c = self.bench.core
        self.master.append(0 if (c.pin_oe & 1) and not (c.pin_out & 1) else 1)


class H:
    MAX_CLOCKS, TAIL_CLOCKS = 27_344_000, 1000

    def __init__(self, msgs, slave):
        self.msgs, self.slave = msgs, slave

    def payload_bits(self, msg):
        return 8 * len(msg)

    def peers(self, bench):
        bench.gpio(self.slave)


def runs(sig):
    out, start = [], 0
    for i in range(1, len(sig) + 1):
        if i == len(sig) or sig[i] != sig[start]:
            out.append((sig[start], start, i - start))
            start = i
    return out


def check(msgs, rec):
    probs = []
    line, m = rec.line, rec.master
    if line[0] != 1 or line[-1] != 1:
        probs.append("line not high at start/end")
    lows = [(s, n) for v, s, n in runs(m) if v == 0]  # master's lows
    # presence: line low while master released, after every reset
    got, i = [], 0
    last_fall = None
    last_release = None
    for s, n in lows:
        us = n / CLK_US
        if last_release is not None and s - last_release < CLK_US:
            probs.append(f"recovery < 1us at {s}")
        if us >= 400:
            if not (480 <= us <= 960):
                probs.append(f"reset low {us} us")
            got.append({"reset": s, "bits": []})
            rel = s + n
            pres = [k for k in range(rel, min(rel + 300 * CLK_US, len(line))) if line[k] == 0 and m[k] == 1]
            if not pres:
                probs.append(f"no presence after reset at {s}")
            last_reset_rel = rel
            last_fall = None
        else:
            if not got:
                probs.append(f"slot before any reset at {s}")
                continue
            if not got[-1]["bits"] and s - last_reset_rel < 481 * CLK_US:
                probs.append(f"first slot {(s - last_reset_rel) / CLK_US} us after reset")
            if last_fall is not None and s - last_fall < 61 * CLK_US:
                probs.append(f"slot {(s - last_fall) / CLK_US} us at {s}")
            if 1 <= us < 15:
                got[-1]["bits"].append(1)
            elif 60 <= us < 120:
                got[-1]["bits"].append(0)
            else:
                probs.append(f"bad low {us} us at {s}")
            last_fall = s
        last_release = s + n
    dec = []
    for g in got:
        b = g["bits"]
        if len(b) % 8:
            probs.append(f"{len(b)} bits after reset at {g['reset']}")
        dec.append([sum(b[k + j] << j for j in range(8)) for k in range(0, len(b) - 7, 8)])
    if dec != msgs:
        probs.append(f"decoded {dec} != sent {msgs}")
    # line view: any line low not from master nor in presence window would show as extra
    return probs, got


def gen(rng):
    msgs, total = [], 0
    for k in range(12):
        left = 240 - total - (11 - k)
        n = rng.randint(1, min(36, left))
        if rng.random() < 0.3:
            n = min(36, left)
        cmd = rng.choice([0xCC, 0x55, 0xA5])
        msg = [cmd] + [rng.randrange(256) for _ in range(n - 1)]
        if rng.random() < 0.1:
            msg = [cmd] + [rng.choice([0, 255]) for _ in range(n - 1)]
        msgs.append(msg)
        total += n
    return msgs


async def one(msgs, handin):
    b = ModelBench()
    sl = Slave()
    rec = b.monitor(Rec(b))
    problems, log = await r5common.run(b, H(msgs, sl), handin, msgs)
    return problems, log, b.cycles, rec


def main():
    seed = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    nruns = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    A = r5common.load(os.path.join(HERE, "handin.py"), "handin")
    bad = 0
    for r in range(nruns):
        rng = random.Random(seed * 1000 + r)
        msgs = gen(rng)
        if r == 0:
            msgs[0] = [0xCC]
            msgs[1] = [0x55] + [255] * 35
        problems, log, cyc, rec = asyncio.run(one(msgs, A))
        p2, got = check(msgs, rec)
        maxused = max(u - l for _, u, l in log if l is not None)
        print(f"run {r}: {sum(map(len, msgs))} bytes, {cyc} clocks "
              f"({cyc / 50e3:.1f} ms), host words over limit by max {maxused}, "
              f"problems: {problems + p2 or 'none'}")
        bad += bool(problems or p2)
    # timing summary of the last run
    lows = [n / CLK_US for v, s, n in runs(rec.master) if v == 0]
    print("distinct master low widths (us):", sorted(set(lows)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
