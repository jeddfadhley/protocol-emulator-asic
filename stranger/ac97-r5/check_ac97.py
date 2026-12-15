"""My own check of the hand-in (not the judge): runs handin.py exactly like
stranger/kit/run_handin.py (same r5common.run, same host-word rule), but
with a BIT_CLK codec model on pin 0, and decodes the recorded pins with an
AC-link decoder written from TASK.md.

    python3 stranger/ac97/check_ac97.py [--seed S] [--n N] [--phase P] [--slow K]

--slow K makes every host write take K clocks (a stand-in for the RTL
bench, where writes go over SPI).
"""
import argparse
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

CLK = 50e6
BCLK = 12.288e6


class BitClk:
    """BIT_CLK as TASK.md describes it: a rising edge every 4 or 5 clocks
    (4.069 on average, the 5s spread evenly), high for 2 clocks."""

    def __init__(self, phase=0.0):
        self.n = 0
        self.ratio = CLK / BCLK
        self.acc = phase
        self.next_rise = int(phase) + 3
        self.hi_left = 0

    def level(self, n):
        return self._lv[n]

    def step(self, wires):
        # decide the level of the NEXT cycle (the bench applies it then)
        m = self.n + 1
        if m >= self.next_rise:
            self.hi_left = 2
            self.acc += self.ratio
            self.next_rise = int(self.acc) + 3
        lvl = self.hi_left > 0
        if self.hi_left:
            self.hi_left -= 1
        self.n += 1
        return (0, 1) if lvl else (1, 0)


class Recorder:
    def __init__(self, bench):
        self.bench, self.samples = bench, []

    def step(self, wires):
        self.samples.append(wires & 0xFFFF)


class Msgs:
    def __init__(self, bits, tail=1000):
        self._bits, self.MAX_CLOCKS, self.TAIL_CLOCKS = iter(bits), 1_000_000, tail

    def payload_bits(self, msg):
        return next(self._bits)


def payload_bits(m):
    c = m["cmd"]
    b = 12 + 20 * sum(v is not None for v in m["pcm"])
    if c is not None:
        b += 10 + (16 if not c["read"] else 0)
    return b


def rand_msg(rng):
    r = rng.random()
    cmd = None
    if r < 0.7:
        rd = rng.randrange(2)
        cmd = {"codec": rng.randrange(4), "read": rd, "reg": rng.randrange(64) * 2}
        if not rd:
            cmd["data"] = rng.randrange(0x10000)
    mode = rng.randrange(4)
    pcm = []
    for _ in range(10):
        if mode == 0:
            pcm.append(None)
        elif mode == 1:
            pcm.append(rng.choice([0, 0xFFFFF, 0x80000, 0x00001, rng.randrange(1 << 20)]))
        else:
            pcm.append(rng.randrange(1 << 20) if rng.random() < 0.5 else None)
    return {"cmd": cmd, "pcm": pcm}


def expected_frame(m):
    c, pcm = m["cmd"], m["pcm"]
    tag = 0
    s1 = s2 = 0
    cid = 0
    if c is not None:
        cid = c["codec"]
        s1 = c["read"] << 19 | c["reg"] << 12
        if not c["read"]:
            s2 = c["data"] << 4
        if cid == 0:
            tag |= 1 << 14
            if not c["read"]:
                tag |= 1 << 13
    slots = [s1, s2]
    for k, v in enumerate(pcm):
        if v is not None:
            tag |= 1 << (12 - k)
        slots.append(v or 0)
    if c is not None or any(v is not None for v in pcm):
        tag |= 1 << 15
    tag |= cid
    bits = [(tag >> (15 - i)) & 1 for i in range(16)]
    for s in slots:
        bits += [(s >> (19 - i)) & 1 for i in range(20)]
    return bits


def decode(samples):
    """Returns (frames as bit lists, problems). Codec view: SYNC and SDATA
    are sampled on each falling BIT_CLK edge; they must not change on the
    clock at which BIT_CLK falls (TASK.md timing limits)."""
    probs = []
    clk = [s & 1 for s in samples]
    falls = [n for n in range(1, len(clk)) if clk[n - 1] and not clk[n]]
    fallset = set(falls)
    for n in range(1, len(samples)):
        ch = (samples[n] ^ samples[n - 1]) & (3 << 8)
        if ch and n in fallset:
            probs.append(f"SYNC/SDATA change at clock {n}, where BIT_CLK falls")
    sync = [(samples[f] >> 8) & 1 for f in falls]
    sd = [(samples[f] >> 9) & 1 for f in falls]
    # SYNC runs
    rises = [i for i in range(1, len(sync)) if sync[i] and not sync[i - 1]]
    if sync and sync[0]:
        probs.append("SYNC high at the first falling edge")
    frames = []
    for j, i in enumerate(rises):
        w = 0
        while i + w < len(sync) and sync[i + w]:
            w += 1
        if w != 16:
            probs.append(f"SYNC pulse {j} is {w} BIT_CLKs")
        if j + 1 < len(rises) and rises[j + 1] - i != 256:
            probs.append(f"frame {j}: SYNC period {rises[j + 1] - i}")
        bits = sd[i + 1:i + 257]
        if len(bits) < 256:
            probs.append(f"frame {j} cut short")
        frames.append(bits)
    return frames, probs


async def run(args, msgs):
    b = ModelBench()
    clk = BitClk(args.phase)
    b.gpio(clk)
    rec = b.monitor(Recorder(b))
    if args.slow:
        inner = b.write

        async def slow_write(addr, value):
            await b.run(args.slow - 1)
            await inner(addr, value)
        b.write = slow_write
    H = Msgs([payload_bits(m) for m in msgs])
    A = r5common.load(os.path.join(HERE, "handin.py"), "handin")
    problems, log = await r5common.run(b, H, A, msgs)
    return b, rec, problems, log


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--phase", type=float, default=0.0)
    ap.add_argument("--slow", type=int, default=0)
    ap.add_argument("-v", action="store_true")
    ap.add_argument("--msgs", help="MSGS.json as run_handin.py takes it")
    a = ap.parse_args()
    rng = random.Random(a.seed)
    msgs = [rand_msg(rng) for _ in range(a.n)]
    if a.msgs:
        import json
        msgs = [it["msg"] for it in json.load(open(a.msgs))]
        a.n = len(msgs)
    b, rec, problems, log = asyncio.run(run(a, msgs))
    over = [(p, u, l) for p, u, l in log if l is not None and u > l]
    frames, probs = decode(rec.samples)
    bad = 0
    if len(frames) != len(msgs):
        probs.append(f"{len(frames)} frames for {len(msgs)} messages")
    for k, (f, m) in enumerate(zip(frames, msgs)):
        e = expected_frame(m)
        if f != e:
            bad += 1
            if bad <= 3:
                diff = [i for i in range(256) if i >= len(f) or f[i] != e[i]]
                probs.append(f"frame {k} differs at bits {diff[:12]} msg={m}")
    ok = not problems and not probs and not over
    if a.v or not ok:
        for p in problems + probs:
            print("  ", p)
        print("   max host writes/limit:", max(((u, l) for _, u, l in log if l), default=None))
    print(f"seed {a.seed} n {a.n} phase {a.phase} slow {a.slow}: {b.cycles} clocks, "
          f"{len(frames)} frames, {bad} bad -> {'OK' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
