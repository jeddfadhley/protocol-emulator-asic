"""Self-check: run handin.py with a host model on SDA and decode the line.

    python3 stranger/am230x/check.py [seed] [--trace FILE]

Host model (TASK.md, "The other side"): pulls pin 0 low for 50,000 clocks
from clock 500,000 + k * 500,000, k = 0..11. The decoder is written from
TASK.md only and checks every limit there.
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

US = 50  # clocks per microsecond


class HostDev:
    def __init__(self, bench):
        self.b = bench

    def step(self, wires):
        n = self.b.cycles
        for k in range(12):
            s = 500_000 + k * 500_000
            if s <= n < s + 50_000:
                return 1
        return 0


class Rec:
    def __init__(self):
        self.ch, self.last, self.n = [], None, 0

    def step(self, wires):
        v = wires & 1
        if v != self.last:
            self.ch.append((self.n, v))
            self.last = v
        self.n += 1


class H:
    MAX_CLOCKS = 13_682_500
    TAIL_CLOCKS = 1000

    def __init__(self, msgs):
        self.msgs = msgs

    def payload_bits(self, msg):
        return 32

    def peers(self, bench):
        bench.gpio(HostDev(bench))


def expected_bits(m):
    rh = m["rh"] & 0xFFFF
    t = m["t"]
    tf = (0x8000 | -t) if t < 0 else t
    b = [rh >> 8, rh & 255, tf >> 8, tf & 255]
    b.append(sum(b) & 255)
    v = 0
    for x in b:
        v = v << 8 | x
    return v


def decode(ch, end):
    """ch: [(clock, level)]; returns list of problems and decoded 40-bit words."""
    probs, words = [], []
    # low pulses: (start, end)
    lows = []
    for i, (n, v) in enumerate(ch):
        if v == 0:
            e = ch[i + 1][0] if i + 1 < len(ch) else end
            lows.append((n, e))
    if ch and ch[0][1] == 0:
        probs.append("line starts low")
    i = 0
    k = 0
    while i < len(lows):
        s, e = lows[i]
        exp_s = 500_000 + k * 500_000
        if not (s == exp_s or abs(s - exp_s) <= 2) or not abs((e - s) - 50_000) <= 2:
            probs.append(f"start {k}: low {s}..{e} not the host's 1 ms start")
        rel = e
        pulses = lows[i + 1:i + 1 + 42]
        if len(pulses) < 42:
            probs.append(f"reply {k}: only {len(pulses)} low pulses")
            break

        def lim(name, val, lo, hi):
            if not (lo * US <= val <= hi * US):
                probs.append(f"reply {k}: {name} = {val / US:.2f} us not in {lo}..{hi}")
        resp = pulses[0]
        lim("Tgo", resp[0] - rel, 20, 200)
        lim("Trel", resp[1] - resp[0], 75, 85)
        lim("Treh", pulses[1][0] - resp[1], 75, 85)
        w = 0
        for j in range(40):
            p, q = pulses[1 + j], pulses[2 + j]
            lim(f"TLOW[{j}]", p[1] - p[0], 48, 55)
            hi = q[0] - p[1]
            if hi > 50 * US:
                lim(f"TH1[{j}]", hi, 68, 75)
                w = w << 1 | 1
            else:
                lim(f"TH0[{j}]", hi, 22, 30)
                w = w << 1
        ten = pulses[41]
        lim("Ten", ten[1] - ten[0], 45, 55)
        words.append(w)
        nxt = 500_000 + (k + 1) * 500_000
        if ten[1] >= nxt:
            probs.append(f"reply {k} runs into start {k + 1}")
        i += 43
        k += 1
    if k != 12:
        probs.append(f"{k} replies, expected 12")
    return probs, words


def rand_msgs(rng):
    out = []
    for _ in range(12):
        c = rng.random()
        if c < 0.4:
            m = {"rh": rng.randint(0, 1000), "t": rng.randint(-400, 800)}
        else:
            m = {"rh": rng.randint(0, 65535), "t": rng.randint(-32767, 32767)}
        if m["t"] == 0 and rng.random() < 0.5:
            m["t"] = 0
        out.append(m)
    return out


def main():
    seed = int(sys.argv[1]) if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else 1
    rng = random.Random(seed)
    msgs = rand_msgs(rng)
    if seed == 0:  # corners
        msgs = [{"rh": 652, "t": -101}, {"rh": 0, "t": 0}, {"rh": 65535, "t": 32767},
                {"rh": 65535, "t": -32767}, {"rh": 0, "t": -1}, {"rh": 1, "t": 1},
                {"rh": 0x8000, "t": -32768 + 1}, {"rh": 0xFF00, "t": 0x00FF},
                {"rh": 0x00FF, "t": -0x00FF}, {"rh": 1000, "t": -400},
                {"rh": 1000, "t": 800}, {"rh": 0xAAAA, "t": 0x5555}]
    A = r5common.load(os.path.join(HERE, "handin.py"), "handin")
    b = ModelBench()
    rec = b.monitor(Rec())
    problems, log = asyncio.run(r5common.run(b, H(msgs), A, msgs))
    print("host log:", [(p, u, lim) for p, u, lim in log][:3], "...")
    print("host problems:", problems)
    probs, words = decode(rec.ch, rec.n)
    for k, (m, w) in enumerate(zip(msgs, words)):
        e = expected_bits(m)
        if w != e:
            probs.append(f"reply {k}: got {w:010x} expected {e:010x} for {m}")
    if "--trace" in sys.argv:
        with open(sys.argv[sys.argv.index("--trace") + 1], "w") as f:
            for n, v in rec.ch:
                f.write(f"{n} {v}\n")
    print(f"{b.cycles} clocks, {len(words)} replies decoded")
    print("PROBLEMS:" if probs or problems else "ALL OK", *probs[:20], sep="\n  ")
    return 1 if probs or problems else 0


if __name__ == "__main__":
    sys.exit(main())
