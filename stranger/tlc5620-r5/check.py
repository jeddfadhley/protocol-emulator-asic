"""Independent checker for a TLC5620 trace (written from TASK.md).

    python3 stranger/tlc5620/check.py MSGS.json TRACE.txt

Decodes words (bits on CLK falling edges while LOAD high, transferred on the
LOAD falling edge) and checks every timing limit of TASK.md in clocks
(50 ns -> 3 clocks, 250 ns -> 13 clocks, 1000 ns -> 50 clocks).
"""
import json
import sys

CLK, DATA, LOAD, LDAC = 8, 9, 10, 11


def load_trace(path):
    ch = [tuple(int(t, 16) if i else int(t) for i, t in enumerate(l.split())) for l in open(path)]
    return ch


def main():
    msgs = [it["msg"] for it in json.load(open(sys.argv[1]))]
    ch = load_trace(sys.argv[2])
    end = ch[-1][0] + 1
    # per-signal edge lists: (clock, new level)
    edges = {p: [] for p in (CLK, DATA, LOAD, LDAC)}
    prev = None
    for n, v in ch:
        for p in edges:
            b = v >> p & 1
            if prev is None or (prev >> p & 1) != b:
                edges[p].append((n, b))
        prev = v

    def level(p, n):
        lv = None
        for t, b in edges[p]:
            if t > n:
                break
            lv = b
        return lv

    errs = []
    clk_f = [t for t, b in edges[CLK][1:] if b == 0]
    clk_r = [t for t, b in edges[CLK][1:] if b == 1]
    data_ch = [t for t, b in edges[DATA][1:]]
    load_f = [t for t, b in edges[LOAD][1:] if b == 0]
    load_r = [t for t, b in edges[LOAD][1:] if b == 1]
    # LDAC: low the whole test
    if any(b for _, b in edges[LDAC]):
        errs.append("LDAC went high")
    # CLK pulse widths
    ce = edges[CLK]
    for (t0, b0), (t1, _) in zip(ce, ce[1:]):
        if t1 - t0 < 3:
            errs.append(f"CLK {'high' if b0 else 'low'} pulse {t1 - t0} clocks at {t0}")
    for lst, name in ((clk_f, "fall"), (clk_r, "rise")):
        for a, b in zip(lst, lst[1:]):
            if b - a < 50:
                errs.append(f"CLK {name} spacing {b - a} clocks at {a}")
    # data setup/hold around each falling edge; LOAD must be high
    for f in clk_f:
        before = [t for t in data_ch if t <= f]
        after = [t for t in data_ch if t > f]
        if before and f - before[-1] < 3:
            errs.append(f"tsu(DATA-CLK) {f - before[-1]} at {f}")
        if after and after[0] - f < 3:
            errs.append(f"tv(DATA-CLK) {after[0] - f} at {f}")
        if level(LOAD, f) != 1 or level(LOAD, f - 1) != 1:
            errs.append(f"CLK fall at {f} while LOAD low")
    # LOAD timing
    for lf in load_f:
        prior = [f for f in clk_f if f <= lf]
        if prior and lf - prior[-1] < 3:
            errs.append(f"tsu(CLK-LOAD) {lf - prior[-1]} at {lf}")
        rise = [r for r in load_r if r > lf]
        if not rise:
            errs.append(f"LOAD never rises after {lf}")
        elif rise[0] - lf < 13:
            errs.append(f"tw(LOAD) {rise[0] - lf} at {lf}")
    for lr in load_r:
        nxt = [f for f in clk_f if f > lr]
        if nxt and nxt[0] - lr < 3:
            errs.append(f"tsu(LOAD-CLK) {nxt[0] - lr} at {lr}")
    # decode
    words, bits, last = [], [], 0
    for lf in load_f:
        bl = [f for f in clk_f if last <= f < lf]
        bits = [level(DATA, f - 1) for f in bl]
        words.append(bits)
        last = lf
    trailing = [f for f in clk_f if f >= last]
    if trailing:
        errs.append(f"{len(trailing)} CLK falls after the last LOAD")
    got = []
    for w in words:
        if len(w) != 11:
            errs.append(f"word with {len(w)} bits: {w}")
            continue
        v = int("".join(map(str, w)), 2)
        got.append({"dac": v >> 9, "rng": v >> 8 & 1, "value": v & 0xFF})
    if got != msgs:
        errs.append(f"decoded {got}\n expected {msgs}")
    # idle at end
    last_v = ch[-1][1]
    if not (last_v >> LOAD & 1) or (last_v >> CLK & 1):
        errs.append("not idle at the end (LOAD high, CLK low)")
    print(f"{len(got)} words decoded, {len(clk_f)} CLK falls, trace {end} clocks")
    if clk_f:
        hi = [t1 - t0 for (t0, b0), (t1, _) in zip(ce[1:], ce[2:]) if b0]
        lo = [t1 - t0 for (t0, b0), (t1, _) in zip(ce[1:], ce[2:]) if not b0]
        print(f"CLK high {min(hi)}..{max(hi)}, low {min(lo)}..{max(lo)}, "
              f"fall spacing min {min(b - a for a, b in zip(clk_f, clk_f[1:]))} clocks")
    print("OK" if not errs else "ERRORS:\n" + "\n".join(errs[:30]))
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
