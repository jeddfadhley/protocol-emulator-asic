"""Test signal generator for the Maple bus receiver (my own, from TASK.md).

    python3 gen.py OUTDIR SEED [--corner fast|slow|mixed|hold25|hold50|idlemin]
                               [--n N] [--maxlen L]

Writes OUTDIR/sig_SEED.txt and OUTDIR/msgs_SEED.json for run_receive.py.
Time is modelled in ns and sampled at 20 ns with a random phase.
"""
import argparse
import json
import os
import random

CLK = 20.0
A, B = 1 << 16, 1 << 17


def frame_bits(msg):
    d = msg["data"]
    hdr = msg["command"] << 24 | msg["recipient"] << 16 | msg["sender"] << 8 | len(d)
    bys = []
    for w in [hdr] + d:
        bys += [(w >> (8 * i)) & 0xFF for i in range(4)]
    cs = 0
    for b in bys:
        cs ^= b
    bys.append(cs)
    return [(b >> (7 - i)) & 1 for b in bys for i in range(8)]


def gen_frame(bits, rng, corner, t):
    """Edges [(time, line, level)] for one frame starting at time t."""
    if corner in ("fast", "idlemax_fast"):
        T = 480.0
    elif corner == "slow":
        T = 1000.0
    else:
        T = rng.uniform(480, 1000)

    def bit_time():
        if corner == "fast":
            return 480.0 if rng.random() < .5 else min(1000, T * rng.uniform(1.0, 1.1))
        if corner == "slow":
            return 1000.0 if rng.random() < .5 else max(480, T * rng.uniform(0.9, 1.0))
        if corner == "jitter":
            return min(1000, max(480, T * rng.choice([0.9, 1.1])))
        return min(1000, max(480, T * rng.uniform(0.9, 1.1)))

    def hold(bt):
        if corner == "hold25":
            f = 0.25
        elif corner == "hold50":
            f = 0.5
        else:
            f = rng.uniform(0.25, 0.5)
        return max(120.0, f * bt)

    ev = []
    half = T / 2
    ev.append((t, "A", 0))                     # start: A falls, B high
    t += half
    for _ in range(4):
        ev.append((t, "B", 0)); t += half
        ev.append((t, "B", 1)); t += half
    ev.append((t, "A", 1))                     # A rises
    # B takes bit 0's level some time before the first A fall
    tb = t + rng.uniform(0.1, 0.4) * T
    ev.append((tb, "B", bits[0]))
    t += max(half, rng.uniform(0.5, 1.0) * T)  # first A fall
    for i, b in enumerate(bits):
        clk, dat = ("A", "B") if i % 2 == 0 else ("B", "A")
        # clock falls at t; data line already holds b
        ev.append((t, clk, 0))
        bt = bit_time()
        if i + 1 < len(bits):
            ev.append((t + hold(bt), clk, bits[i + 1]))  # fallen line: next data
            ev.append((t + hold(bt), dat, 1))            # other line: next clock
            t += bt
        else:
            # end pattern: B stays low, A goes high, A falls/rises twice, B rises
            h = hold(bt)
            ta = t + h
            ev.append((ta, "A", 1))
            ta += half
            for _ in range(2):
                ev.append((ta, "A", 0)); ta += half
                ev.append((ta, "A", 1)); ta += half
            ev.append((ta, "B", 1))
            t = ta
    return ev, t


def build(msgs, rng, corner):
    t = 0.0
    ev = []
    for m in msgs:
        idle = 2000.0 if corner == "idlemin" else 200000.0 if corner.startswith("idlemax") else (rng.uniform(2000, 200000) if rng.random() < .2
                                                    else rng.uniform(2000, 8000))
        t += idle
        e, t = gen_frame(frame_bits(m), rng, corner, t)
        ev += e
    t += 5000
    ev.sort(key=lambda x: x[0])
    phase = rng.uniform(0, CLK)
    n = int(t / CLK) + 1
    out = []
    lv = {"A": 1, "B": 1}
    j = 0
    last = None
    for c in range(n):
        ts = c * CLK + phase
        while j < len(ev) and ev[j][0] <= ts:
            lv[ev[j][1]] = ev[j][2]
            j += 1
        v = (A if lv["A"] else 0) | (B if lv["B"] else 0)
        if v != last:
            out.append((c, v))
            last = v
    out.append((n, last))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir")
    ap.add_argument("seed", type=int)
    ap.add_argument("--corner", default="mixed")
    ap.add_argument("--n", type=int, default=6)
    ap.add_argument("--maxlen", type=int, default=255)
    ap.add_argument("--fixlen", type=int, default=-1)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    msgs = []
    for _ in range(a.n):
        r = rng.random()
        ln = a.fixlen if a.fixlen >= 0 else 0 if r < .2 else (a.maxlen if r < .3 else rng.randint(0, min(a.maxlen, 12)))
        msgs.append({"command": rng.randrange(256), "recipient": rng.randrange(256),
                     "sender": rng.randrange(256),
                     "data": [rng.getrandbits(32) for _ in range(ln)]})
    sig = build(msgs, rng, a.corner)
    os.makedirs(a.outdir, exist_ok=True)
    with open(os.path.join(a.outdir, f"sig_{a.seed}.txt"), "w") as f:
        for c, v in sig:
            f.write(f"{c} {v:x}\n")
    with open(os.path.join(a.outdir, f"msgs_{a.seed}.json"), "w") as f:
        json.dump([{"msg": m, "bits": 32 + 32 * len(m["data"])} for m in msgs], f)


if __name__ == "__main__":
    main()
