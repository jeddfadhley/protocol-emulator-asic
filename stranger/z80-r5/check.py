"""Independent-ish checker for the Z80 bus trace (written from TASK.md).

    python3 stranger/z80/check.py MSGS.json TRACE.txt

Decodes machine cycles from the strobes/CLK, compares them with the messages
and checks the TASK.md timing limits. One sample = 20 ns.
"""
import json
import sys

NS = 20
M1, MREQ, IORQ, RD, WR, CLK = range(6)


def load(path):
    ch = []
    for line in open(path):
        n, v = line.split()
        ch.append((int(n), int(v, 16)))
    return ch


def expand(ch, end):
    s = []
    for i, (n, v) in enumerate(ch):
        nxt = ch[i + 1][0] if i + 1 < len(ch) else end
        s.extend([v] * (nxt - n))
    return s


def bit(v, i):
    return v >> i & 1


def data(v):
    return bit(v, 7) | ((v >> 8) & 0x7F) << 1


def main():
    msgs = [it["msg"] for it in json.load(open(sys.argv[1]))]
    ch = load(sys.argv[2])
    s = expand(ch, ch[-1][0] + 50)
    errs = []
    if any(bit(s[0], p) == 0 for p in range(5)):
        errs.append("strobe low at clock 0")
    rises = [t for t in range(1, len(s)) if bit(s[t], CLK) and not bit(s[t - 1], CLK)]
    falls = [t for t in range(1, len(s)) if not bit(s[t], CLK) and bit(s[t - 1], CLK)]
    # clock checks
    for a, b in zip(rises, rises[1:]):
        if (b - a) * NS < 250:
            errs.append(f"rise period {(b-a)*NS} at {a}")
    for a, b in zip(falls, falls[1:]):
        if (b - a) * NS < 250:
            errs.append(f"fall period {(b-a)*NS} at {a}")
    for r in rises:
        f = next((f for f in falls if f > r), None)
        if f is not None and (f - r) * NS < 110:
            errs.append(f"high {(f-r)*NS} at {r}")
    for f in falls:
        r = next((r for r in rises if r > f), None)
        if r is not None and (r - f) * NS < 110:
            errs.append(f"low {(r-f)*NS} at {f}")
    # strobe edges, each must be at an allowed time after a clock edge
    edges = []
    for t in range(1, len(s)):
        for p in range(5):
            if bit(s[t], p) != bit(s[t - 1], p):
                edges.append((t, p, bit(s[t], p)))
    names = ["/M1", "/MREQ", "/IORQ", "/RD", "/WR"]

    def prev_edge(t, lst):
        c = [x for x in lst if x <= t]
        return c[-1] if c else None

    # decode cycles: a cycle starts at a rise where all strobes high and some
    # strobe goes low before the next-but-one rise
    out = []
    claimed = set()
    ri = 0
    while ri < len(rises):
        t1 = rises[ri]
        if not all(bit(s[t1 - 1], p) for p in range(5)):
            ri += 1
            continue
        # find first strobe fall after t1
        nxt = [e for e in edges if e[0] > t1 and e[2] == 0]
        if not nxt:
            break
        first = nxt[0][0]
        if ri + 1 < len(rises) and first > rises[ri + 1] + 5:
            # nothing in T1; maybe I/O (falls after T2 rise)
            pass
        # the T-state edges
        R = rises[ri:ri + 6]
        F = [f for f in falls if f > t1][:6]
        def low(p, t):
            return bit(s[t], p) == 0
        if low(M1, first) and first < F[0]:
            kind = "M1"
            # T1 rise R0, T1 fall F0, T2 R1 F1, T3 R2 F2, T4 R3 F3
            exp = {M1: [(R[0], 0, 100), (R[2], 1, 100)],
                   MREQ: [(F[0], 0, 85), (R[2], 1, 85), (F[2], 0, 85), (F[3], 1, 85)],
                   RD: [(F[0], 0, 95), (R[2], 1, 85)]}
            sample = R[2]
            dwin = (R[2] - 2, None)   # 35 ns before rise -> 2 samples
            byte_t = R[2] - 1
            nT = 4
        else:
            # look at strobe state 3 clocks after T1 fall and after T2 rise
            st = s[F[0] + 4]
            st2 = s[R[1] + 4]
            if low(MREQ, F[0] + 4) and low(RD, F[0] + 4):
                kind = "MR"
                exp = {MREQ: [(F[0], 0, 85), (F[2], 1, 85)], RD: [(F[0], 0, 95), (F[2], 1, 85)]}
                byte_t = F[2] - 1
                nT = 3
            elif low(MREQ, F[0] + 4):
                kind = "MW"
                exp = {MREQ: [(F[0], 0, 85), (F[2], 1, 85)], WR: [(F[1], 0, 80), (F[2], 1, 80)]}
                byte_t = R[2] - 1
                nT = 3
            elif low(IORQ, R[1] + 4) and low(RD, R[1] + 4):
                kind = "IR"
                exp = {IORQ: [(R[1], 0, 75), (F[3], 1, 85)], RD: [(R[1], 0, 85), (F[3], 1, 85)]}
                byte_t = F[3] - 1
                nT = 4
            elif low(IORQ, R[1] + 4) and low(WR, R[1] + 4):
                kind = "IW"
                exp = {IORQ: [(R[1], 0, 75), (F[3], 1, 85)], WR: [(R[1], 0, 80), (F[3], 1, 80)]}
                byte_t = R[3] - 1
                nT = 4
            else:
                errs.append(f"unknown cycle at {t1}")
                ri += 1
                continue
        end = R[nT] if len(R) > nT else len(s)
        cyc_edges = [e for e in edges if t1 <= e[0] < end]
        want = []
        for p, lst in exp.items():
            for (ref, lvl, mx) in lst:
                want.append((p, lvl, ref, mx))
        if len(cyc_edges) != len(want):
            errs.append(f"{kind} at {t1}: {len(cyc_edges)} strobe edges, want {len(want)}: {cyc_edges}")
        for (p, lvl, ref, mx) in want:
            m = [e for e in cyc_edges if e[1] == p and e[2] == lvl and e[0] >= ref]
            if not m or (m[0][0] - ref) * NS > mx:
                errs.append(f"{kind} at {t1}: {names[p]}->{lvl} not within {mx} ns of {ref}: {m}")
        # data stability: from setup point to /RD high (reads) or end (writes)
        if kind in ("M1",):
            a, b = R[2] - 2, [e for e in cyc_edges if e[1] == RD and e[2] == 1][0][0]
        elif kind in ("MR",):
            a, b = F[2] - 3, [e for e in cyc_edges if e[1] == RD and e[2] == 1][0][0]
        elif kind == "IR":
            a, b = F[3] - 3, [e for e in cyc_edges if e[1] == RD and e[2] == 1][0][0]
        elif kind == "MW":
            a, b = F[0] + 8, end
        else:
            a, b = F[0] + 8, end
        vals = {data(s[t]) for t in range(a, b + 1) if t < len(s)}
        if len(vals) != 1:
            errs.append(f"{kind} at {t1}: data not stable {a}..{b}: {vals}")
        # forbidden combos: /M1 alone without MREQ only at T1 of M1; check at end
        out.append([kind, data(s[byte_t])])
        claimed.update(cyc_edges)
        ri += nT
    stray = [e for e in edges if e not in claimed]
    if stray:
        errs.append(f"{len(stray)} strobe edges outside decoded cycles, first {stray[:4]}")
    # the strobe combination at every CLK edge must be a legal one
    legal = {0x1F, 0x1E, 0x14, 0x1D, 0x15, 0x0D, 0x13, 0x0B}
    bad = [t for t in range(len(s)) if (s[t] & 0x1F) not in legal]
    if bad:
        errs.append(f"illegal strobe combination at {bad[:4]}")
    # /MREQ pulse widths
    lowstart = None
    lasthigh = None
    for (t, p, l) in edges:
        if p != MREQ:
            continue
        if l == 0:
            if lasthigh is not None and (t - lasthigh) * NS < 110:
                errs.append(f"/MREQ high {(t-lasthigh)*NS} at {t}")
            lowstart = t
        else:
            if lowstart is not None and (t - lowstart) * NS < 220:
                errs.append(f"/MREQ low {(t-lowstart)*NS} at {t}")
            lasthigh = t
    wl = None
    for (t, p, l) in edges:
        if p == WR:
            if l == 0:
                wl = t
            elif (t - wl) * NS < 220:
                errs.append(f"/WR low {(t-wl)*NS} at {t}")
    flat = [list(c) for m in msgs for c in m]
    if out != flat:
        for i, (a, b) in enumerate(zip(out, flat)):
            if a != b:
                errs.append(f"cycle {i}: got {a} want {b}")
                break
        if len(out) != len(flat):
            errs.append(f"{len(out)} cycles decoded, {len(flat)} expected")
    print(f"{len(out)} cycles decoded, {len(flat)} expected, {len(errs)} problems")
    for e in errs[:30]:
        print("  ", e)
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
