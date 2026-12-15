"""Decode an ST7735 4-line serial write trace and check TASK.md's limits.

    python3 stranger/st7735/check.py MSGS.json TRACE.txt [--make N SEED]

Trace lines: "<clock> <24-bit hex>"; CSX = bit 8, SCL = 9, SDA = 10, D/CX = 11.
One clock = 20 ns. A pin change at clock n is treated as happening at n.
"""
import bisect
import json
import random
import sys

NS = 20
CSX, SCL, SDA, DCX = 8, 9, 10, 11


def load_trace(path):
    ch = []
    for line in open(path):
        n, v = line.split()
        ch.append((int(n), int(v, 16)))
    return ch


def decode(ch):
    errs = []
    lvl = lambda v, b: (v >> b) & 1
    # edge lists per pin: (time, new level)
    edges = {p: [] for p in (CSX, SCL, SDA, DCX)}
    prev = ch[0][1]
    for t, v in ch[1:]:
        for p in edges:
            if lvl(v, p) != lvl(prev, p):
                edges[p].append((t, lvl(v, p)))
        prev = v

    times = {p: [tt for tt, _ in edges[p]] for p in edges}
    ctimes = [tt for tt, _ in ch]

    def last_change(p, t):      # last change of pin p at or before t
        i = bisect.bisect_right(times[p], t)
        return times[p][i - 1] if i else None

    def next_change(p, t):      # first change of pin p strictly after t
        i = bisect.bisect_right(times[p], t)
        return times[p][i] if i < len(times[p]) else None

    def level_at(t):
        i = bisect.bisect_right(ctimes, t)
        return ch[max(i - 1, 0)][1]

    # CSX windows: (fall time, rise time or None)
    wins = []
    start_low = lvl(ch[0][1], CSX) == 0
    cur = None
    for t, l in edges[CSX]:
        if l == 0:
            cur = t
        else:
            if cur is not None:
                wins.append((cur, t))
            cur = None
    if cur is not None:
        wins.append((cur, None))
    # CSX high pulse widths
    for i, (t, l) in enumerate(edges[CSX]):
        if l == 1 and i + 1 < len(edges[CSX]):
            w = (edges[CSX][i + 1][0] - t) * NS
            if w < 40:
                errs.append(f"tCHW {w} ns at {t}")
    scl_r = [t for t, l in edges[SCL] if l == 1]
    scl_f = [t for t, l in edges[SCL] if l == 0]
    # SCL cycles and widths inside CSX low
    def in_win(t):
        for a, b in wins:
            if a < t and (b is None or t < b):
                return (a, b)
        return None
    for lst, name in ((scl_r, "rise"), (scl_f, "fall")):
        for a, b in zip(lst, lst[1:]):
            if in_win(a) and in_win(a) == in_win(b) and (b - a) * NS < 66:
                errs.append(f"tSCYCW {name} {(b - a) * NS} ns at {a}")
    for t, l in edges[SCL]:
        nx = next_change(SCL, t)
        if nx is not None and in_win(t):
            w = (nx - t) * NS
            if w < 15:
                errs.append(f"SCL {'high' if l else 'low'} {w} ns at {t}")
    # bytes
    bytes_out = []          # (dcx, value, window)
    for a, b in wins:
        rs = [t for t in scl_r if a < t and (b is None or t < b)]
        if not rs:
            continue
        if (rs[0] - a) * NS < 15:
            errs.append(f"tCSS {(rs[0] - a) * NS} ns at {a}")
        if b is not None and (b - rs[-1]) * NS < 15:
            errs.append(f"tCSH {(b - rs[-1]) * NS} ns at {b}")
        if len(rs) % 8:
            errs.append(f"CSX window at {a}: {len(rs)} rising edges, byte cut")
        for t in rs:
            for p, nm in ((SDA, "SDA"), (DCX, "D/CX")):
                lc = last_change(p, t)
                if lc is not None and (t - lc) * NS < 10:
                    errs.append(f"{nm} setup {(t - lc) * NS} ns at {t}")
                nc = next_change(p, t)
                if nc is not None and (nc - t) * NS < 10:
                    errs.append(f"{nm} hold {(nc - t) * NS} ns at {t}")
        for k in range(0, len(rs) - len(rs) % 8, 8):
            grp = rs[k:k + 8]
            val = 0
            for t in grp:
                val = val << 1 | lvl(level_at(t - 1), SDA)  # level just before the rise
            d0 = lvl(level_at(grp[0] - 1), DCX)
            # D/CX constant from first rise to the fall after the 8th rise
            fall = next((f for f in scl_f if f > grp[-1]), None)
            end = fall if fall is not None else grp[-1]
            for tt, _ in edges[DCX]:
                if grp[0] - 1 < tt < end:
                    errs.append(f"D/CX changed inside byte at {tt}")
            bytes_out.append((d0, val, a))
    # SCL rising edges outside any window
    for t in scl_r:
        if not in_win(t):
            errs.append(f"SCL rise at {t} outside a CSX-low window")
    return bytes_out, errs


def group(bytes_out):
    msgs, cur = [], None
    for d, v, _ in bytes_out:
        if d == 0:
            cur = {"cmd": v, "data": []}
            msgs.append(cur)
        else:
            if cur is None:
                return None
            cur["data"].append(v)
    return msgs


def make(n, seed):
    r = random.Random(seed)
    out = []
    for i in range(n):
        k = 0 if i == n - 1 else r.choice([0, 1, 2, 3, 4, r.randint(0, 128), 128, 127])
        m = {"cmd": r.randint(0, 255), "data": [r.randint(0, 255) for _ in range(k)]}
        out.append({"msg": m, "bits": 8 * (1 + k)})
    return out


if __name__ == "__main__":
    if sys.argv[1] == "--make":
        json.dump(make(int(sys.argv[2]), int(sys.argv[3])), open(sys.argv[4], "w"))
        sys.exit(0)
    want = [it["msg"] for it in json.load(open(sys.argv[1]))]
    ch = load_trace(sys.argv[2])
    by, errs = decode(ch)
    got = group(by)
    ok = got == want and not errs
    print(f"{len(by)} bytes decoded, {len(got or [])} messages, want {len(want)}")
    for e in errs[:20]:
        print("LIMIT:", e)
    if got != want:
        print("MISMATCH")
        for i, (a, b) in enumerate(zip(got or [], want)):
            if a != b:
                print(" first diff at message", i, a, b)
                break
    print("PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)
