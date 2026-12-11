"""Decode an MCS-48 fetch trace (run_handin.py --trace) and check TASK.md's limits.

    python3 stranger/mcs48/check.py MSGS.json TRACE.txt

One sample per 20 ns clock. An edge is the first sample at the new level.
"""
import json
import sys

NS = 20
ALE, PSEN = 8, 9


def samples(path):
    ch = [tuple(int(x, 16 if i else 10) for i, x in enumerate(l.split())) for l in open(path)]
    out = []
    for i, (n, v) in enumerate(ch):
        end = ch[i + 1][0] if i + 1 < len(ch) else n + 1
        out += [v] * (end - n)
    return out


def main():
    msgs = [it["msg"] for it in json.load(open(sys.argv[1]))]
    s = samples(sys.argv[2])
    bit = lambda k, p: (s[k] >> p) & 1
    bus = lambda k: s[k] & 0xFF
    p2 = lambda k: (s[k] >> 10) & 0xF
    errs = []
    # edges
    ale_r = [k for k in range(1, len(s)) if bit(k, ALE) and not bit(k - 1, ALE)]
    ale_f = [k for k in range(1, len(s)) if not bit(k, ALE) and bit(k - 1, ALE)]
    ps_f = [k for k in range(1, len(s)) if not bit(k, PSEN) and bit(k - 1, PSEN)]
    ps_r = [k for k in range(1, len(s)) if bit(k, PSEN) and not bit(k - 1, PSEN)]
    # sample 0 is the chip's reset level (strap); idle levels from sample 1
    if bit(1, PSEN) == 0 or bit(1, ALE) == 1:
        errs.append("bad idle levels at sample 1")
    ps_r = [x for x in ps_r if x > 1]
    got = []
    mins = {}

    def lim(name, val, lo=None, hi=None):
        mins.setdefault(name, [val, val])
        mins[name][0] = min(mins[name][0], val)
        mins[name][1] = max(mins[name][1], val)
        if (lo is not None and val < lo) or (hi is not None and val > hi):
            errs.append(f"{name} = {val} ns")

    for i, r in enumerate(ale_r):
        f = next(x for x in ale_f if x > r)
        lim("tLL", (f - r) * NS, lo=150)
        if i:
            lim("tCY", (r - ale_r[i - 1]) * NS, lo=1360)
        prev_pr = [x for x in ps_r if x <= r]
        if prev_pr:
            lim("tCA2", (r - prev_pr[-1]) * NS, lo=320)
        nxt = ale_r[i + 1] if i + 1 < len(ale_r) else len(s)
        pf = [x for x in ps_f if f < x < nxt]
        if not pf:
            continue  # non-fetch cycle
        if len(pf) > 1:
            errs.append(f"cycle {i}: {len(pf)} /PSEN pulses")
        pf = pf[0]
        pr = next(x for x in ps_r if x > pf)
        if any(bit(k, ALE) for k in range(f, pr + 1)):
            errs.append(f"cycle {i}: ALE high before /PSEN rose")
        lim("tLAFC2", (pf - f) * NS, lo=60)
        lim("tCC2", (pr - pf) * NS, lo=350)
        # address: tAL setup (70 ns before ALE fall = 3.5 samples -> 4), tLA hold 50 ns (2.5 -> 3)
        a_lo = bus(f - 1)
        a_hi = p2(f - 1)
        for k in range(f - 4, f + 3):
            if bus(k) != a_lo:
                errs.append(f"cycle {i}: A0-A7 unstable at ALE fall {k - f:+d}")
        for k in range(f - 4, pr + 1):
            if p2(k) != a_hi:
                errs.append(f"cycle {i}: A8-A11 changed at {k - f:+d}")
        # data: from 210 ns after /PSEN falls through first sample with /PSEN high
        d = bus(pr)
        for k in range(pf + (210 + NS - 1) // NS, pr + 1):
            if bus(k) != d:
                errs.append(f"cycle {i}: data changed at /PSEN fall {k - pf:+d}")
        got.append({"addr": a_hi << 8 | a_lo, "data": d})
        # extra: how early is the data valid
        first = pr
        while first - 1 > pf and bus(first - 1) == d:
            first -= 1
        lim("tRD2(actual)", (first - pf) * NS, hi=210)
        # data hold after /PSEN rise (samples with /PSEN high and data still there)
        h = pr
        while h + 1 < len(s) and bus(h + 1) == d:
            h += 1
        lim("data hold samples after rise", (h - pr + 1) * NS)
    want = [{"addr": m["addr"], "data": m["data"]} for m in msgs]
    if got != want:
        errs.append(f"decoded {len(got)} fetches, mismatch with {len(want)} messages")
        for g, w in zip(got, want):
            if g != w:
                errs.append(f"  got {g} want {w}")
                break
    print(f"{len(ale_r)} ALE pulses, {len(got)} fetches decoded, {len(want)} messages")
    for k, (lo, hi) in mins.items():
        print(f"  {k}: min {lo} ns, max {hi} ns")
    print("OK" if not errs else "FAIL:\n" + "\n".join(errs[:20]))
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
