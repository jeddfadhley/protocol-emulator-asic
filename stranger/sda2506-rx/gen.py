"""Signal generator for testing the hand-in (my reading of TASK.md).

python3 gen.py OUTDIR SEED N [corner]    corner: rand (default), fast, slow, mix
writes OUTDIR/sig.txt and OUTDIR/msgs.json
"""
import json
import os
import random
import sys

US = 50          # clocks per microsecond at 50 MHz
OPS = tuple(os.environ.get("OPS", "read,write,erase").split(","))
CLK, DATA, CE = 1 << 16, 1 << 17, 1 << 18


def gen(msgs, rng, corner="rand"):
    def t(lo, hi):                      # a time in us, in clocks
        if corner == "fast":
            v = lo
        elif corner == "slow":
            v = hi
        elif corner == "mix":
            v = rng.choice((lo, hi))
        else:
            v = rng.uniform(lo, hi)
        return max(1, int(round(v * US)))

    ev = []                             # (clock, clk, data, ce)
    now = [0]
    st = {"clk": 0, "data": 1, "ce": 1}

    def put(dt, **kw):
        now[0] += dt
        st.update(kw)
        ev.append((now[0], st["clk"], st["data"], st["ce"]))

    put(0)
    put(t(5, 100))                      # idle
    for m in msgs:
        a, op = m["addr"], m["op"]
        if op == "write":
            bits = [(m["data"] >> i) & 1 for i in range(8)]
        else:
            bits = []
        bits += [(a >> i) & 1 for i in range(7)] + [0 if op == "read" else 1]
        # shift-in, CE# high, CLK low
        for i, b in enumerate(bits):
            low = t(5, 20)
            pre = rng.randint(US, low - US) if corner == "rand" else (US if corner != "slow" else low - US)
            if i == 0:
                put(0, data=b)          # first bit set while idle (CLK low)
                put(low)
            else:
                put(pre, data=b)
                put(low - pre)
            put(0, clk=1)
            put(t(5, 20), clk=0)
        if op == "read":
            put(t(5, 20), ce=0)         # last falling CLK to CE#
            put(rng.randint(1, US), data=1)   # controller releases DATA
            d = m["data"]
            put(t(5, 20) - st_dt(ev))   # CE# to first rising edge (approx)
            for i in range(8):
                put(0, clk=1)
                hi = t(5, 20)
                od = t(0.5, 2)
                put(od, data=(d >> i) & 1)
                put(hi - od, clk=0)
                hold = rng.choice((1, 2, rng.randint(1, US))) if corner == "rand" else 1
                put(hold, data=1)       # memory releases DATA
                if i < 7:
                    put(t(5, 20) - hold)
            put(t(5, 20), ce=1)
        else:
            sel = 0 if op == "write" else 1
            gap = t(5, 20)
            dch = rng.randint(US, gap) if corner == "rand" else gap
            put(dch, data=sel)          # dch == gap: DATA changes with CE#
            put(gap - dch, ce=0)
            put(t(5000, 10000), ce=1)
            put(rng.randint(0, US * 3), data=1)
        put(t(5, 100))                  # CE# high between commands
    put(US * 50)
    return ev


def st_dt(ev):
    return ev[-1][0] - ev[-2][0]


def write(ev, path):
    at = {}
    for c, k, d, e in ev[:-1]:
        at[c] = CLK * k | DATA * d | CE * e         # the last change at a clock wins
    with open(path, "w") as f:
        last = None
        for c in sorted(at):
            if at[c] != last:
                f.write(f"{c} {at[c]:x}\n")
                last = at[c]
        f.write(f"{ev[-1][0]} {last:x}\n")


def rand_msgs(rng, n):
    out = []
    for _ in range(n):
        op = rng.choice(OPS)
        m = {"op": op, "addr": rng.randrange(128)}
        if op != "erase":
            m["data"] = rng.randrange(256)
        out.append(m)
    return out


def bits(m):
    return {"read": 16, "write": 17, "erase": 9}[m["op"]]


if __name__ == "__main__":
    out, seed, n = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    corner = sys.argv[4] if len(sys.argv) > 4 else "rand"
    rng = random.Random(seed)
    msgs = rand_msgs(rng, n)
    if seed == 0:
        msgs[:4] = [{"op": "write", "addr": 127, "data": 0}, {"op": "read", "addr": 0, "data": 255},
                    {"op": "erase", "addr": 127}, {"op": "read", "addr": 127, "data": 0}][:n]
    os.makedirs(out, exist_ok=True)
    write(gen(msgs, rng, corner), os.path.join(out, "sig.txt"))
    json.dump([{"msg": m, "bits": bits(m)} for m in msgs], open(os.path.join(out, "msgs.json"), "w"))
