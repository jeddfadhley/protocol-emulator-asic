"""Self-check for the LPC hand-in (not part of the judged interface).

    cd <repo> && python3 stranger/lpc/check.py [N_RANDOM_MSGS] [SEED]

Runs handin.py on the model with the same host-word rule (r5common.run), a
peripheral model on LAD written from TASK.md, records every pin every clock,
then decodes the LPC cycles and checks the TASK.md timing limits.
"""
import asyncio
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(TOP, "sw"))
sys.path.insert(0, os.path.join(TOP, "stranger", "kit"))
import r5common                                  # noqa: E402
from pemu.bench import ModelBench                # noqa: E402

FRAME, CLK = 8, 9


def lad(w):
    return w & 0xF


class Peripheral:
    """Samples on rising LCLK, answers I/O and memory reads with SYNC 0000,
    two DATA nibbles (low first), TAR 1111 then release; changes LAD only on
    falling LCLK edges. Drives push-pull while it owns the bus."""

    def __init__(self, data_fn):
        self.prev_clk = 0
        self.state = "idle"
        self.n = 0
        self.queue = []      # nibbles to drive on the next falling edges (None = release)
        self.drive = None
        self.data_fn = data_fn
        self.served = []

    def step(self, wires):
        clk = wires >> CLK & 1
        fr = wires >> FRAME & 1
        d = lad(wires)
        if clk and not self.prev_clk:            # rising edge: sample
            self._sample(fr, d)
        elif not clk and self.prev_clk:          # falling edge: change LAD
            if self.queue:
                self.drive = self.queue.pop(0)
        self.prev_clk = clk
        if self.drive is None:
            return 0
        return (~self.drive & 0xF, self.drive & 0xF)

    def _sample(self, fr, d):
        if not fr:
            self.state = "start" if d == 0 else "idle"
            self.queue, self.drive = [], None
            return
        if self.state == "start":
            if d in (0x0, 0x4):
                self.kind, self.addr, self.left = d, 0, 4 if d == 0 else 8
                self.state = "addr"
            else:
                self.state = "idle"
        elif self.state == "addr":
            self.addr = self.addr << 4 | d
            self.left -= 1
            if not self.left:
                self.state = "tar1"
        elif self.state == "tar1":
            self.state = "tar2"
        elif self.state == "tar2":
            # host has released; we drive from the falling edge after TAR2's
            # rising edge? No: SYNC must be on the next rising edge, so change
            # LAD on the falling edge that follows this rising edge.
            v = self.data_fn(self.kind, self.addr)
            self.served.append((self.kind, self.addr))
            self.queue = [0x0, v & 0xF, v >> 4 & 0xF, 0xF, None]
            self.state = "idle"


def check(samples, msgs):
    problems = []
    clk = [w >> CLK & 1 for w in samples]
    fr = [w >> FRAME & 1 for w in samples]
    ld = [lad(w) for w in samples]
    rises = [i for i in range(1, len(samples)) if clk[i] and not clk[i - 1]]
    if not rises:
        return ["no LCLK"], []
    t0 = rises[0]
    # LCLK phases
    i = t0
    while i < len(samples):
        j = i
        while j < len(samples) and clk[j] == clk[i]:
            j += 1
        if j < len(samples):
            if clk[i] and j - i != 2:
                problems.append(f"clock {i}: high phase {j - i}")
            if not clk[i] and j - i < 2:
                problems.append(f"clock {i}: low phase {j - i}")
        elif clk[i]:
            problems.append(f"clock {i}: recording ends with LCLK high")
        i = j
    # edge placement
    for i in range(t0, len(samples)):
        if ld[i] != ld[i - 1] and clk[i]:
            problems.append(f"clock {i}: LAD changes while LCLK high")
        if fr[i] != fr[i - 1]:
            if not (clk[i] and clk[i - 1] and not clk[i - 2]):
                problems.append(f"clock {i}: LFRAME# changes off the 2nd high clock")
    # strict extra: host LAD changes only on the 2nd low clock (both samples low)
    # decode at rising edges
    vals = [(fr[r], ld[r]) for r in rises]
    cycles = []
    k = 0
    while k < len(vals):
        f, d = vals[k]
        if f == 0:
            # LFRAME# low run: last one counts
            while k + 1 < len(vals) and vals[k + 1][0] == 0:
                k += 1
            if vals[k][1] != 0:
                problems.append(f"edge {k}: START nibble {vals[k][1]:x}")
                k += 1
                continue
            body = vals[k + 1:]
            if not body:
                problems.append("START at the end")
                break
            ct = body[0][1]
            n = {0x0: 4, 0x4: 8}.get(ct)
            if n is None:
                problems.append(f"edge {k}: CYCTYPE {ct:x}")
                k += 1
                continue
            total = 1 + n + 2 + 1 + 2 + 2
            seg = body[:total]
            if len(seg) < total:
                problems.append(f"edge {k}: cycle cut short ({len(seg)} of {total})")
                break
            if any(f2 == 0 for f2, _ in seg):
                problems.append(f"edge {k}: LFRAME# low inside the cycle")
            addr = 0
            for _, nib in seg[1:1 + n]:
                addr = addr << 4 | nib
            rest = [d2 for _, d2 in seg[1 + n:]]
            if rest[0] != 0xF or rest[1] != 0xF:
                problems.append(f"edge {k}: TAR {rest[0]:x}{rest[1]:x}")
            if rest[2] != 0:
                problems.append(f"edge {k}: SYNC {rest[2]:x}")
            data = rest[3] | rest[4] << 4
            cycles.append(({0: "io", 4: "mem"}[ct], addr, data))
            k += 1 + total
        else:
            if d != 0xF:
                problems.append(f"edge {k}: idle LAD {d:x}")
            k += 1
    want = [(m["cycle"], m["addr"]) for m in msgs]
    got = [(c, a) for c, a, _ in cycles]
    if got != want:
        problems.append(f"decoded {len(got)} cycles, want {len(want)}; first diff at "
                        + str(next((i for i, (g, w) in enumerate(zip(got, want)) if g != w), min(len(got), len(want)))))
    return problems, cycles


class Rec:
    def __init__(self):
        self.samples = []

    def step(self, wires):
        self.samples.append(wires)


class H:
    MAX_CLOCKS = 5_000_000
    TAIL_CLOCKS = 500

    def __init__(self, msgs):
        self.msgs = msgs

    def payload_bits(self, m):
        return 17 if m["cycle"] == "io" else 33


def gen(rng, n):
    out = [{"cycle": "io", "addr": 0}, {"cycle": "io", "addr": 0xFFFF},
           {"cycle": "mem", "addr": 0}, {"cycle": "mem", "addr": 0xFFFFFFFF},
           {"cycle": "mem", "addr": 0xFFFFFFF0}, {"cycle": "io", "addr": 0x1234},
           {"cycle": "mem", "addr": 0x89ABCDEF}]
    for _ in range(n):
        if rng.random() < 0.5:
            out.append({"cycle": "io", "addr": rng.randrange(0x10000)})
        else:
            out.append({"cycle": "mem", "addr": rng.randrange(1 << 32)})
    return out


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    msgs = gen(random.Random(seed), n)
    A = r5common.load(os.path.join(HERE, "handin.py"), "handin")
    b = ModelBench()
    slow = int(os.environ.get("SLOW", "0"))
    if slow:   # mimic the RTL's SPI host: every access takes `slow` more clocks
        w0, r0 = b.write, b.read

        async def sw(a, v):
            await b.run(slow)
            await w0(a, v)

        async def sr(a, pop=True):
            await b.run(slow)
            return await r0(a, pop)
        b.write, b.read = sw, sr
    per =b.gpio(Peripheral(lambda kind, a: (a * 7 + kind) & 0xFF))
    rec = b.monitor(Rec())
    problems, log = asyncio.run(r5common.run(b, H(msgs), A, msgs))
    over = [(p, u, l) for p, u, l in log if l is not None and u > l]
    print(f"{b.cycles} clocks; max host writes per send "
          f"{max(u for p, u, l in log if p.startswith('send'))}; over limit: {over}")
    p2, cycles = check(rec.samples, msgs)
    problems += p2
    print(f"decoded {len(cycles)} cycles of {len(msgs)}; peripheral served {len(per.served)}")
    bad_data = [c for c in cycles if c[2] != (c[1] * 7 + (4 if c[0] == 'mem' else 0)) & 0xFF]
    if bad_data:
        problems.append(f"{len(bad_data)} cycles with wrong DATA from the peripheral")
    for p in problems[:20]:
        print("PROBLEM:", p)
    print("OK" if not problems else f"{len(problems)} problems")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
