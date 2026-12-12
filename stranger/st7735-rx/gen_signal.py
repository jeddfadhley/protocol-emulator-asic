"""Test signal generator for the ST7735 receiver (development tool).

    python3 gen_signal.py OUTDIR SEED [corner] [--lens a,b,...]

Writes OUTDIR/signal.txt and OUTDIR/msgs.json for stranger/kit/run_receive.py.
Timing from TASK.md, in whole 20 ns clocks:
  SCL per message 1..12.5 MHz, duty 25..75 %, each edge jittered +-1 clock;
  every high/low phase >= 1 clock, rise-to-rise and fall-to-fall >= 4,
  high <= 40 clocks; extra low between bytes 0..100 clocks;
  SDA changes in [previous fall, rise - 1]; D/CX changes >= 1 clock after
  the byte's last fall and >= 1 clock before the next byte's first rise;
  CSX falls 1..50 clocks before the first rise, rises 1..50 after the last
  fall, stays high 2..250 clocks.
Corners: rand (default), fast (minimum gaps, 4-clock periods with 1-clock
highs or lows, SDA changing right at the fall), slow (1 MHz, long gaps),
mixed (each message picks fast/slow/rand).
"""
import json
import os
import random
import sys

CSX, SCL, SDA, DCX = 16, 17, 18, 19


def messages(rng, lens=None):
    out = []
    for i in range(12):
        n = lens[i] if lens else rng.choice([0, 1, 2, 3, 4, 6, rng.randrange(0, 257),
                                             rng.randrange(0, 257), 256])
        out.append({"cmd": rng.randrange(256), "params": [rng.randrange(256) for _ in range(n)]})
    return out


def build(msgs, rng, corner):
    t = 0
    ev = []                     # (clock, bit, level)
    lv = {CSX: 1, SCL: 0, SDA: 0, DCX: 1}

    def put(c, b, v):
        ev.append((c, b, v))

    t = 20
    for m in msgs:
        mode = corner if corner != "mixed" else rng.choice(["fast", "slow", "rand"])
        if mode == "fast":
            period, duty = 4.0, rng.choice([0.25, 0.75, 0.5])
        elif mode == "slow":
            period, duty = 50.0, rng.uniform(0.25, 0.75)
        else:
            period, duty = 50.0 / rng.uniform(1, 12.5), rng.uniform(0.25, 0.75)
        jit = 0 if mode == "fast" else 1
        gap = (lambda: 0) if mode == "fast" else (lambda: rng.choice([0, 0, rng.randrange(0, 101)]))
        lead = 1 if mode == "fast" else rng.randrange(1, 51)
        # CSX falls
        put(t, CSX, 0)
        dcx_at = t if mode == "fast" else rng.randrange(t - 1, t + lead) if t else t
        byts = [(m["cmd"], 0)] + [(p, 1) for p in m["params"]]
        r_prev = f_prev = -100
        first = t + lead
        last_fall = None
        cur_dcx = None
        for bi, (val, dc) in enumerate(byts):
            for k in range(8):
                bit = val >> (7 - k) & 1
                if bi == 0 and k == 0:
                    nominal = first
                else:
                    nominal = r_prev + period + (gap() if k == 0 else 0)
                    if mode == "fast" and rng.random() < 0.5:
                        nominal = r_prev + 4
                r = int(round(nominal + rng.randint(-jit, jit)))
                r = max(r, r_prev + 4, f_prev + 1)
                if bi == 0 and k == 0:
                    r = first
                if mode == "fast":
                    h = rng.choice([1, 3, 2, 1])
                else:
                    h = int(round(period * duty + rng.randint(-jit, jit)))
                h = max(1, min(h, 40))
                f = max(r + h, f_prev + 4, r + 1)
                # SDA: changes in [f_prev, r - 1]
                lo = f_prev if f_prev >= 0 else t
                lo = max(lo, t)
                c = r - 1 if mode != "fast" else lo
                if mode != "fast":
                    c = rng.randrange(lo, r)
                if k == 0:
                    # D/CX for this byte: >= 1 after the last fall, >= 1 before this rise
                    lo2 = (last_fall + 1) if last_fall is not None else t
                    if dc != cur_dcx:
                        dch = rng.randrange(min(lo2, r - 1), r) if mode != "fast" else min(lo2, r - 1)
                        put(dch, DCX, dc)
                        cur_dcx = dc
                put(c, SDA, bit)
                put(r, SCL, 1)
                put(f, SCL, 0)
                r_prev, f_prev = r, f
            last_fall = f_prev
        tail = 1 if mode == "fast" else rng.randrange(1, 51)
        hi = 2 if mode == "fast" else rng.randrange(2, 251)
        put(f_prev + tail, CSX, 1)
        t = f_prev + tail + hi
    end = t + 400
    # after the last message: SDA low and D/CX high
    put(t, SDA, 0)
    put(t, DCX, 1)
    ev.sort(key=lambda e: e[0])
    v = 1 << CSX | 1 << DCX
    rows = [(0, v)]
    i = 0
    for c in range(1, end):
        while i < len(ev) and ev[i][0] <= c:
            _, b, x = ev[i]
            v = (v & ~(1 << b)) | (x << b)
            i += 1
        if v != rows[-1][1]:
            rows.append((c, v))
    rows.append((end, v))
    return rows


def main():
    out, seed = sys.argv[1], int(sys.argv[2])
    corner = sys.argv[3] if len(sys.argv) > 3 and not sys.argv[3].startswith("--") else "rand"
    lens = None
    if "--lens" in sys.argv:
        lens = [int(x) for x in sys.argv[sys.argv.index("--lens") + 1].split(",")]
    rng = random.Random(seed)
    msgs = messages(rng, lens)
    rows = build(msgs, rng, corner)
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "signal.txt"), "w") as f:
        for c, v in rows:
            f.write(f"{c} {v:x}\n")
    with open(os.path.join(out, "msgs.json"), "w") as f:
        json.dump([{"msg": m, "bits": 8 * (1 + len(m["params"]))} for m in msgs], f)
    print(f"{out}: {rows[-1][0]} clocks, {sum(1 + len(m['params']) for m in msgs)} bytes")


if __name__ == "__main__":
    main()
