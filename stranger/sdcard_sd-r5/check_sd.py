"""My own checker (not the judge): runs handin.py on the model with an SD card
model on CMD/CLK, records every clock, decodes tokens and checks TASK.md limits.

    python3 stranger/sdcard_sd/check_sd.py [seed] [nmsgs]
"""
import asyncio
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(TOP, "sw"))
sys.path.insert(0, os.path.join(TOP, "stranger", "kit"))
import r5common                              # noqa: E402
from pemu.bench import ModelBench            # noqa: E402

CLK, CMD = 8, 0
RCA = 0x1234
RLEN = {0: 0, 2: 136, 3: 48, 7: 48, 8: 48, 9: 136, 10: 136}


def crc7(bits):
    r = 0
    for b in bits:
        fb = ((r >> 6) & 1) ^ b
        r = (r << 1) & 0x7F
        if fb:
            r ^= 0x09
    return r


def token_bits(cmd, arg):
    b = [0, 1] + [(cmd >> (5 - i)) & 1 for i in range(6)] + [(arg >> (31 - i)) & 1 for i in range(32)]
    c = crc7(b)
    return b + [(c >> (6 - i)) & 1 for i in range(7)] + [1]


def answers(cmd, arg):
    if cmd == 8 and (arg >> 8) & 0xF != 1:
        return 0
    if cmd in (7, 9, 10) and (arg >> 16) != RCA:
        return 0
    return RLEN[cmd]


class Card:
    """Samples CMD on rising CLK; answers after N_CR cycles, changing CMD
    1-2 clocks after a falling edge."""

    def __init__(self, rng):
        self.rng, self.prev_clk, self.bits, self.state = rng, 1, [], "idle"
        self.low, self.pending, self.resp, self.wait = 0, None, [], 0
        self.log = []

    def step(self, wires):
        clk, cmd = (wires >> CLK) & 1, (wires >> CMD) & 1
        rise = clk and not self.prev_clk
        fall = (not clk) and self.prev_clk
        self.prev_clk = clk
        if self.pending is not None:
            self.pending[0] -= 1
            if self.pending[0] <= 0:
                self.low = self.pending[1]
                self.pending = None
        if rise:
            if self.state == "idle":
                if cmd == 0:
                    self.bits = [0]
                    self.state = "rx"
            elif self.state == "rx":
                self.bits.append(cmd)
                if len(self.bits) == 48:
                    self.state = "idle"
                    b = self.bits
                    ok = b[1] == 1 and b[47] == 1 and crc7(b[:40]) == int("".join(map(str, b[40:47])), 2)
                    c = int("".join(map(str, b[2:8])), 2)
                    a = int("".join(map(str, b[8:40])), 2)
                    n = answers(c, a) if ok else 0
                    self.log.append((c, a, ok, n))
                    if n:
                        ncr = 5 if c == 2 else self.rng.randint(2, 64)
                        r = [0, 0] + [self.rng.randint(0, 1) for _ in range(n - 3)] + [1]
                        self.resp = [1] * (ncr - 1) + r   # bit for each following cycle
                        self.state = "tx"
            elif self.state == "tx" and not self.resp:
                self.state = "idle"
        if fall and self.state == "tx" and self.resp:
            v = self.resp.pop(0)
            self.pending = [self.rng.randint(1, 2), 0 if v == 0 else 0]
            self.pending[1] = (1 << CMD) if v == 0 else 0
        return self.low


class Rec:
    def __init__(self, bench):
        self.bench, self.s = bench, []

    def step(self, wires):
        self.s.append(wires)


class H:
    MAX_CLOCKS, TAIL_CLOCKS = 50_000_000, 1000

    def __init__(self, rng):
        self.rng = rng

    def payload_bits(self, msg):
        return 38


def check(samples, msgs):
    errs = []
    clk = [(v >> CLK) & 1 for v in samples]
    cmd = [(v >> CMD) & 1 for v in samples]
    rises = [k for k in range(1, len(samples)) if clk[k] and not clk[k - 1]]
    for i in range(1, len(rises)):
        if rises[i] - rises[i - 1] < 125:
            errs.append(f"period {rises[i]-rises[i-1]} at {rises[i]}")
    for k in rises:
        if cmd[k] != cmd[k - 1]:
            errs.append(f"CMD changes in rising clock {k}")
    s = [cmd[k] for k in rises]   # CMD at each rising edge
    i, mi, last_end, first = 0, 0, None, True
    high_run = 0
    while i < len(s):
        if s[i] == 1:
            high_run += 1
            i += 1
            continue
        if mi >= len(msgs):
            errs.append(f"unexpected start bit at cycle {i}")
            break
        m = msgs[mi]
        if first:
            if high_run < 74:
                errs.append(f"only {high_run} high cycles before first command")
            if rises[i] < 50000:
                errs.append(f"first start bit at clock {rises[i]} < 1 ms")
            first = False
        if last_end is not None and i - last_end - 1 < 8:
            errs.append(f"N_RC/N_CC {i-last_end-1} < 8 before msg {mi}")
        want = token_bits(m["cmd"], m["arg"])
        got = s[i:i + 48]
        if got != want:
            errs.append(f"msg {mi} token mismatch")
        end = i + 47
        n = answers(m["cmd"], m["arg"])
        i = end + 1
        if n:
            j = i
            while j < len(s) and s[j] == 1:
                j += 1
            ncr = j - end
            if not (2 <= ncr <= 64):
                errs.append(f"msg {mi}: N_CR {ncr}")
            i = j + n
            last_end = i - 1
            if last_end >= len(s) or s[last_end] != 1:
                errs.append(f"msg {mi}: response truncated / no end bit")
        else:
            last_end = end
        mi += 1
        high_run = 0
    if mi != len(msgs):
        errs.append(f"only {mi} of {len(msgs)} messages decoded")
    if last_end is not None and len(s) - 1 - last_end < 8:
        errs.append("fewer than 8 trailing cycles")
    return errs, len(rises)


def main():
    seed = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 12
    rng = random.Random(seed)
    msgs = []
    for _ in range(n):
        c = rng.choice([0, 2, 3, 7, 8, 9, 10])
        if c in (7, 9, 10) and rng.random() < 0.8:
            a = RCA << 16 | rng.randint(0, 0xFFFF)
        elif c == 8 and rng.random() < 0.8:
            a = rng.randint(0, 0xFFFFF000 >> 12) << 12 | 0x100 | rng.randint(0, 255)
        else:
            a = rng.choice([0, 0xFFFFFFFF, rng.randint(0, 0xFFFFFFFF)])
        msgs.append({"cmd": c, "arg": a})
    A = r5common.load(os.path.join(HERE, "handin.py"), "handin")
    b = ModelBench()
    card = b.gpio(Card(random.Random(seed + 1000)))
    rec = b.monitor(Rec(b))
    problems, log = asyncio.run(r5common.run(b, H(rng), A, msgs))
    errs, ncyc = check(rec.s, msgs)
    print(f"seed {seed}: {len(msgs)} msgs, {b.cycles} clocks, {ncyc} CLK cycles, host writes {[u for _, u, _ in log]}")
    print("card saw:", [(c, hex(a), ok, r) for c, a, ok, r in card.log])
    print("host rule:", problems or "OK")
    print("checks:", errs or "OK")
    return 1 if errs or problems else 0


if __name__ == "__main__":
    sys.exit(main())
