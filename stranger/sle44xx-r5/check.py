"""Self-check for the SLE 4442 hand-in (not part of the judged firmware).

Runs handin.py exactly like stranger/kit/run_handin.py (r5common.run, same
host-word rule), but attaches a card model written from TASK.md, then decodes
the recorded pins independently and checks every TASK.md timing limit.

    python3 stranger/sle44xx/check.py [--seed N] [--n N] [--msgs FILE.json]
"""
import argparse
import asyncio
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(TOP, "sw"))
sys.path.insert(0, os.path.join(TOP, "stranger", "kit"))
import r5common                      # noqa: E402
from pemu.bench import ModelBench    # noqa: E402

CLK_HZ = 50_000_000
US = 50                              # clocks per microsecond
RST, CLK, IO = 8, 9, 0
ATR = [0xA2, 0x13, 0x10, 0x91]
PROC_PULSES = {0x38: 255, 0x39: 255, 0x3C: 124, 0x33: 2}
READS = (0x30, 0x31, 0x34)


class Card:
    """SLE 4442 behaviour as TASK.md states it. Changes I/O 2 us after a
    falling CLK edge. Pulls I/O low (returns mask) when it outputs 0."""

    def __init__(self):
        self.prev = None
        self.out = 1            # level the card puts on I/O (1 = released)
        self.pending = []       # (clock, level)
        self.n = 0
        self.state = "off"
        self.bits = []
        self.mem = [random.Random(1).randrange(256) for _ in range(256)]
        self.log = []

    def _schedule(self, level):
        self.pending.append((self.n + 2 * US, level))

    def _bitstream(self, data):
        for b in data:
            for i in range(8):
                yield (b >> i) & 1

    def step(self, wires):
        rst, clk, io = (wires >> RST) & 1, (wires >> CLK) & 1, (wires >> IO) & 1
        if self.prev is not None:
            prst, pclk, pio = self.prev
            rise, fall = clk and not pclk, pclk and not clk
            if rst and not prst and not clk:
                if self.state in ("out",):
                    self.log.append(("break", self.n))
                    self.state = "idle"
                    self._schedule(1)
                else:
                    self.state = "reset"
            if self.state == "reset" and fall and rst:
                # TASK.md: ATR bits valid from a falling CLK edge to the next;
                # bit 1 from the reset pulse's fall, released at the 32nd ATR fall
                self.state = "atr"
                self.stream = self._bitstream(ATR)
                self._schedule(next(self.stream))
            elif self.state == "atr" and fall:
                try:
                    self._schedule(next(self.stream))
                except StopIteration:
                    self.state = "idle"
                    self._schedule(1)
            # command entry
            if clk and pclk and pio and not io and self.state == "idle":
                self.state, self.bits = "cmd", []
            elif self.state == "cmd" and rise:
                self.bits.append(io)
            elif self.state == "cmd" and clk and pclk and io and not pio:
                bits = self.bits
                v = [sum(bits[8 * k + i] << i for i in range(8)) for k in range(3)] if len(bits) in (24, 25) else None
                self.log.append(("cmd", self.n, v, len(bits)))
                self.state = "stopped"
                self.cmd = v
            elif self.state == "stopped" and fall:
                c, a, d = self.cmd or (0, 0, 0)
                if c in READS:
                    data = self.mem[a:] if c == 0x30 else [0x07, 0, 0, 0]
                    self.stream = self._bitstream(data)
                    self.state = "out"
                    self._schedule(next(self.stream))
                else:
                    self.state = "proc"
                    self.proc_left = PROC_PULSES.get(c, 2)
                    self._schedule(0)
            elif self.state == "out" and fall:
                try:
                    self._schedule(next(self.stream))
                except StopIteration:
                    self.state = "idle"
                    self._schedule(1)
            elif self.state == "proc" and fall:
                self.proc_left -= 1
                if self.proc_left == 0:
                    self.state = "idle"
                    self._schedule(1)
        self.prev = (rst, clk, io)
        while self.pending and self.pending[0][0] <= self.n:
            self.out = self.pending.pop(0)[1]
        self.n += 1
        return 0 if self.out else 1 << IO


class Rec:
    def __init__(self, bench):
        self.bench, self.s = bench, []

    def step(self, wires):
        self.s.append(wires & 0xFFFF)


class H:
    MAX_CLOCKS = 100_000_000
    TAIL_CLOCKS = 1000

    def __init__(self, card):
        self.card = card

    def payload_bits(self, msg):
        return 24

    def peers(self, bench):
        bench.gpio(self.card)


def edges(samples, pin):
    out, prev = [], (samples[0] >> pin) & 1
    for n, v in enumerate(samples):
        b = (v >> pin) & 1
        if b != prev:
            out.append((n, b))
            prev = b
    return out


def check(samples, msgs):
    """Independent decode + TASK.md limits. Returns (problems, decoded)."""
    P = []
    lvl = lambda n, p: (samples[n] >> p) & 1
    N = len(samples)
    # CLK pulses
    ce = edges(samples, CLK)
    if lvl(0, CLK):
        P.append("CLK starts high")
    pulses = []  # (rise, fall)
    for i in range(0, len(ce) - 1, 2):
        (r, a), (f, b) = ce[i], ce[i + 1]
        assert a == 1 and b == 0
        pulses.append((r, f))
    if len(ce) % 2:
        P.append("CLK ends high")
    for k, (r, f) in enumerate(pulses):
        if f - r < 9 * US:
            P.append(f"pulse {k} high {f - r} clocks")
        if k:
            if r - pulses[k - 1][1] < 9 * US:
                P.append(f"pulse {k} low {r - pulses[k - 1][1]}")
            if r - pulses[k - 1][0] < 20 * US:
                P.append(f"pulse {k} period {r - pulses[k - 1][0]}")
    rises = [r for r, f in pulses]
    falls = [f for r, f in pulses]
    import bisect

    def in_high(n):
        k = bisect.bisect_right(rises, n) - 1
        return k >= 0 and n < pulses[k][1], k

    # RST changes: never while CLK high, setup/hold 1 us
    for n, b in edges(samples, RST):
        hi, k = in_high(n)
        if hi or lvl(n, CLK):
            P.append(f"RST change at {n} while CLK high")
            continue
        if k >= 0 and n - pulses[k][1] < US:
            P.append(f"RST hold at {n}")
        if k + 1 < len(pulses) and pulses[k + 1][0] - n < US:
            P.append(f"RST setup at {n}")
    # I/O changes made by the reader: the reader drives only when PIN_OE[0]
    # (we can't see OE in samples; judge all I/O edges, card included, for
    # the edges inside CLK high) -> start/stop edges
    io_e = edges(samples, IO)
    starts, stops = [], []
    for n, b in io_e:
        hi, k = in_high(n)
        if hi:
            r, f = pulses[k]
            if n - r < US or f - n < US:
                P.append(f"start/stop edge at {n} too close to CLK edge")
            (starts if b == 0 else stops).append((n, k))
        else:
            if k >= 0 and n - pulses[k][1] < US:
                P.append(f"I/O hold at {n} ({n - pulses[k][1]} clocks after fall)")
            if k + 1 < len(pulses) and pulses[k + 1][0] - n < US:
                P.append(f"I/O setup at {n}")
    # reset: RST high pulses
    re_ = edges(samples, RST)
    if len(re_) < 2:
        P.append("no reset")
        return P, []
    r_up, r_dn = re_[0][0], re_[1][0]
    in_reset = [k for k, (r, f) in enumerate(pulses) if r_up < r < r_dn]
    if len(in_reset) != 1:
        P.append(f"{len(in_reset)} CLK pulses during reset")
    first_after = in_reset[-1] + 1 if in_reset else 0
    if len(re_) > 2:
        P.append(f"RST changed {len(re_)} times (breaks?)")
    # decode commands
    dec = []
    kstart = starts[0][1] if starts else len(pulses)
    atr_pulses = kstart - first_after
    if atr_pulses != 32:
        P.append(f"{atr_pulses} ATR pulses before first start (need 32)")
    # ATR bits read at each pulse's rise... valid from fall to next fall
    atr = []
    for k in range(first_after, first_after + 32):
        if k < len(pulses):
            atr.append(lvl(pulses[k][0] + 5 * US, IO))
    atr_bytes = [sum(atr[8 * j + i] << i for i in range(8)) for j in range(len(atr) // 8)]
    stop_by_k = {k: n for n, k in stops}
    for si, (n, k) in enumerate(starts):
        if not lvl(n - 1, IO):
            P.append("I/O not high before start")
        bits = [lvl(pulses[k + 1 + j][0], IO) for j in range(24)]
        ks = k + 25
        if ks not in stop_by_k:
            P.append(f"no stop at pulse {ks} after start {si}")
            continue
        # stop: I/O low before the stop pulse's rise
        if lvl(pulses[ks][0] - 1, IO) != 0:
            P.append("I/O not low before stop rise")
        v = [sum(bits[8 * j + i] << i for i in range(8)) for j in range(3)]
        # pulses until next start
        knext = starts[si + 1][1] if si + 1 < len(starts) else len(pulses)
        tail = knext - ks - 1
        c, a = v[0], v[1]
        if c in READS:
            nexp = 8 * (256 - a if c == 0x30 else 4) + 1
            if tail != nexp:
                P.append(f"cmd {si} {c:02X}: {tail} outgoing pulses, expected {nexp}")
        else:
            # processing: I/O low after stop fall; pulses until released
            sf = pulses[ks][1]
            if tail != PROC_PULSES[c]:
                P.append(f"cmd {si} {c:02X}: {tail} processing pulses, expected {PROC_PULSES[c]}")
            # no pulse after I/O high
            last = pulses[knext - 1][1] if tail else sf
            if lvl(last + 5 * US, IO) != 1:
                P.append(f"cmd {si}: I/O not released at end of processing")
        dec.append(dict(cmd=c, addr=a, data=v[2]))
    for i, (m, d) in enumerate(zip(msgs, dec)):
        if m != d:
            P.append(f"message {i}: sent {m}, decoded {d}")
    if len(dec) != len(msgs):
        P.append(f"{len(dec)} commands decoded, {len(msgs)} sent")
    if any(lvl(N - 1, p) for p in (RST, CLK)) or not lvl(N - 1, IO):
        P.append("not idle at end")
    return P, (atr_bytes, dec)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--n", type=int, default=8)
    ap.add_argument("--msgs")
    ap.add_argument("--trace")
    a = ap.parse_args()
    if a.msgs:
        msgs = [it["msg"] for it in json.load(open(a.msgs))]
    else:
        rng = random.Random(a.seed)
        cmds = [0x30, 0x31, 0x33, 0x34, 0x38, 0x39, 0x3C]
        msgs = [dict(cmd=rng.choice(cmds), addr=rng.randrange(256), data=rng.randrange(256))
                for _ in range(a.n)]
    card = Card()
    b = ModelBench()
    rec = b.monitor(Rec(b))
    A = r5common.load(os.path.join(HERE, "handin.py"), "handin")
    problems, log = asyncio.run(r5common.run(b, H(card), A, msgs))
    print("host:", log if len(log) < 6 else log[:3] + ["..."], "problems:", problems)
    print(f"{b.cycles} clocks ({b.cycles / CLK_HZ * 1e3:.1f} ms)")
    if a.trace:
        with open(a.trace, "w") as f:
            last = None
            for n, v in enumerate(rec.s):
                if v != last:
                    f.write(f"{n} {v:06x}\n")
                    last = v
    P, d = check(rec.s, msgs)
    if d:
        print("ATR:", " ".join(f"{x:02X}" for x in d[0]))
    print("card log:", [(e[0], e[2], e[3]) if e[0] == "cmd" else e for e in card.log][:12])
    print("PROBLEMS:" if P else "waveform OK", *P[:20], sep="\n  ")
    return 1 if (P or problems) else 0


if __name__ == "__main__":
    sys.exit(main())
