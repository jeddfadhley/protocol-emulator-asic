"""Test-signal generator for the Microwire receive hand-in (my own, from TASK.md).

    python3 gen.py OUTDIR SEED N [corner] [--busy-scale S]

corner: rand (default), fast, slow, mixed. Writes OUTDIR/sig_<tag>.txt and
OUTDIR/msgs_<tag>.json for stranger/kit/run_receive.py.
--busy-scale shrinks the ready/busy wait (1-6 ms, WRAL 15 ms) to save model
time; 1.0 is the real range.
"""
import json
import os
import random
import sys

NS = 20.0                     # one clock
CS, SK, DI, DO = 16, 17, 18, 19


def rbits(rng, n):
    return "".join(rng.choice("01") for _ in range(n))


def make_msg(rng):
    x16 = rng.random() < 0.5
    A = rng.randint(6, 10) if x16 else rng.randint(7, 11)
    D = 16 if x16 else 8
    kind = rng.choice(["READ", "READ2", "WRITE", "ERASE", "EWEN", "EWDS", "ERAL", "WRAL"])
    a = rbits(rng, A)
    if kind == "READ":
        m = "10" + a + "0" * D
    elif kind == "READ2":
        m = "10" + a + "0" * (2 * D)
    elif kind == "WRITE":
        m = "01" + a + rbits(rng, D)
    elif kind == "ERASE":
        m = "11" + a
    elif kind == "EWEN":
        m = "0011" + rbits(rng, A - 2)
    elif kind == "EWDS":
        m = "0000" + rbits(rng, A - 2)
    elif kind == "ERAL":
        m = "0010" + rbits(rng, A - 2)
    else:
        m = "0001" + rbits(rng, A - 2) + rbits(rng, D)
    assert 8 <= len(m) <= 44, m
    return kind, m, D


class Sig:
    def __init__(self):
        self.ev = []          # (time_ns, bit, level)

    def set(self, t, bit, lvl):
        self.ev.append((t, bit, lvl))

    def render(self, t_end):
        ev = sorted(self.ev, key=lambda e: e[0])
        v = 1 << DO           # idle: CS, SK, DI low; DO released high
        out, i = [], 0
        n = int(t_end / NS) + 1
        changes = [(0, v)]
        for c in range(n):
            t = c * NS
            while i < len(ev) and ev[i][0] <= t:
                _, b, l = ev[i]
                v = (v | 1 << b) if l else (v & ~(1 << b))
                i += 1
            if v != changes[-1][1]:
                changes.append((c, v))
        return changes, n


def main():
    outdir, seed, n = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    corner = sys.argv[4] if len(sys.argv) > 4 and not sys.argv[4].startswith("--") else "rand"
    bs = float(sys.argv[sys.argv.index("--busy-scale") + 1]) if "--busy-scale" in sys.argv else 1.0
    rng = random.Random(seed)
    s = Sig()
    t = rng.uniform(20_000, 40_000)
    msgs = []
    for _ in range(n):
        kind, m, D = make_msg(rng)
        msgs.append({"msg": m, "bits": len(m)})
        c = corner if corner != "mixed" else rng.choice(["fast", "slow", "rand"])
        if c == "fast":
            hset = lset = float(os.environ.get("MW_FAST_NS", "260"))
        elif c == "slow":
            hset, lset = 2000.0, 2000.0
        else:
            hset, lset = rng.uniform(260, 2000), rng.uniform(260, 2000)

        def half(base):
            if c == "fast":
                return base * rng.choice([0.9, 0.9, 1.1])
            if c == "slow":
                return base * rng.choice([1.1, 1.1, 0.9])
            return base * rng.uniform(0.9, 1.1)
        bits = "1" + m                            # start bit + message
        # CS rises with DI already high (start bit), SK low
        s.set(t, DI, 1)
        s.set(t, CS, 1)
        tcss = 100 if c == "fast" else (4100 if c == "slow" else rng.uniform(100, 4100))
        t += tcss
        for j, b in enumerate(bits):
            if j > 0:
                lo = half(lset)
                # DI changes while SK low, >= 100 ns before the rise
                latest = t + lo - 100
                tdi = latest if c == "fast" else rng.uniform(t + 1, max(t + 1, latest))
                s.set(tdi, DI, int(b))
                t += lo
            s.set(t, SK, 1)
            hi = half(hset)
            t += hi
            s.set(t, SK, 0)
        # last SK fall -> CS fall
        tcsh = 20 if c == "fast" else rng.uniform(20, hset)
        if rng.random() < 0.5:
            s.set(t + rng.uniform(0, tcsh), DI, rng.randint(0, 1))
        t += tcsh
        s.set(t, CS, 0)
        if kind.startswith("READ"):
            # crude DO activity: low for a while inside the frame end
            s.set(t - tcsh - 50, DO, 0)
            s.set(t + 10, DO, 1)
        t += 250 if c == "fast" else rng.uniform(250, 10_000)
        if kind in ("WRITE", "ERASE", "ERAL", "WRAL"):
            s.set(t, DI, 0)
            s.set(t, CS, 1)                       # ready/busy poll, no start bit
            s.set(t + rng.uniform(20, 250), DO, 0)
            busy = rng.uniform(1e6, 15e6 if kind == "WRAL" else 6e6) * bs
            tready = t + max(busy, 1000)
            s.set(tready, DO, 1)
            t = tready + (100 if c == "fast" else rng.uniform(100, 10_000))
            s.set(t, CS, 0)
            t += 250 if c == "fast" else rng.uniform(250, 10_000)
    t += 5000
    changes, total = s.render(t)
    tag = f"{seed}_{corner}"
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, f"sig_{tag}.txt"), "w") as f:
        for cc, v in changes:
            f.write(f"{cc} {v:x}\n")
        f.write(f"{total} {changes[-1][1]:x}\n")
    with open(os.path.join(outdir, f"msgs_{tag}.json"), "w") as f:
        json.dump(msgs, f)
    print(tag, total, "clocks")


if __name__ == "__main__":
    main()
