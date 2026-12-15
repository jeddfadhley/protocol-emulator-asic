"""Strict PLAID decoder/checker, written from TASK.md only.

    python3 stranger/f12b/check.py TRACE.txt MSGS.json [--start CLOCK]

TRACE is run_tx.py's --trace output; the capture starts at --start (the clock
setup() returned, printed by run_tx.py) and ends at the last line's clock +
tail (pass --end). Also checks nominal timing (exact 50/150/50, DAT 25 after
each fall) and reports the minimum hold distance.
"""
import argparse
import json


def expand(path, start, end):
    ch = [tuple(map(lambda t: int(t, 0), (l.split()[0], "0x" + l.split()[1])))
          for l in open(path) if l.strip()]
    clk, dat = [], []
    val = 0
    k = 0
    for n in range(0, end):
        while k < len(ch) and ch[k][0] <= n:
            val = ch[k][1]
            k += 1
        if n >= start:
            clk.append(val & 1)
            dat.append(val >> 1 & 1)
    return clk, dat


def runs(w):
    out, i = [], 0
    while i < len(w):
        j = i
        while j < len(w) and w[j] == w[i]:
            j += 1
        out.append((w[i], i, j - i))
        i = j
    return out


def decode(clk, dat, nominal=True):
    errs, msgs, notes = [], [], []
    if clk[0] or dat[0]:
        errs.append("first sample not idle")
    if clk[-1] or dat[-1]:
        errs.append("last sample not idle")
    falls = [i for i in range(1, len(clk)) if clk[i - 1] == 1 and clk[i] == 0]
    dedges = [i for i in range(1, len(dat)) if dat[i] != dat[i - 1]]
    # hold rule
    import bisect
    mind = 10 ** 9
    for e in dedges:
        k = bisect.bisect_left(falls, e)
        for f in falls[max(0, k - 1):k + 1]:
            mind = min(mind, abs(e - f))
            if abs(e - f) <= 10:
                errs.append(f"hold rule: DAT edge {e}, fall {f}")
    notes.append(f"min |DAT edge - CLK fall| = {mind}")
    rr = runs(clk)
    pulses = []   # (kind, value, rise, fall)
    bursts = []
    cur = None
    for idx, (v, s, n) in enumerate(rr):
        if v == 1:
            if s + n >= len(clk):
                errs.append("cut off: capture ends high")
                break
            if 38 <= n <= 62:
                kind = "S"
            elif 125 <= n <= 175:
                kind = "Y"
            else:
                errs.append(f"bad high run {n} at {s}")
                kind = "?"
            if nominal and n not in (50, 150):
                errs.append(f"non-nominal high {n} at {s}")
            f = s + n
            p = (kind, dat[f], s, f)
            if cur is None:
                cur = []
                bursts.append(cur)
            cur.append(p)
        else:
            if idx == 0:
                continue
            last = idx == len(rr) - 1
            if last:
                if n < 500:
                    errs.append("cut off: final low run < 500")
                cur = None
            elif n >= 500:
                cur = None
            elif 38 <= n <= 62:
                if nominal and n != 50:
                    errs.append(f"non-nominal low {n} at {s}")
            else:
                errs.append(f"bad low run {n} at {s}")
    for b in bursts:
        if b[0][0] != "Y":
            errs.append(f"burst at {b[0][2]} does not start with SYNC")
        frames = []
        for p in b:
            if p[0] == "Y":
                if p[1] != 1:
                    errs.append(f"SYNC value 0 at {p[2]}")
                frames.append([])
            elif frames:
                frames[-1].append(p[1])
        for fr in frames:
            K = len(fr)
            if K % 13 or not 2 <= K // 13 <= 9:
                errs.append(f"bad K {K}")
                continue
            C = K // 13 - 1
            rows = [fr[r * (C + 1):(r + 1) * (C + 1)] for r in range(13)]
            for r, row in enumerate(rows):
                if sum(row) % 2 != 1:
                    errs.append(f"row {r} parity even")
            for j in range(C):
                if sum(rows[r][j] for r in range(13)) % 2:
                    errs.append(f"column {j} parity odd")
            msgs.append([sum(rows[r][j] << (11 - r) for r in range(12)) for j in range(C)])
    if nominal:
        # DAT changes exactly 25 after a fall, or 25 before a burst's first SYNC rise
        fset = set(falls)
        first_sync = {b[0][2] for b in bursts}
        for e in dedges:
            if (e - 25) not in fset and (e + 25) not in first_sync:
                errs.append(f"DAT edge at {e} not 25 after a fall / before a burst")
    return msgs, errs, notes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("trace")
    ap.add_argument("msgs")
    ap.add_argument("--start", type=int, required=True)
    ap.add_argument("--end", type=int, required=True)
    a = ap.parse_args()
    clk, dat = expand(a.trace, a.start, a.end)
    msgs, errs, notes = decode(clk, dat)
    want = [it["msg"] for it in json.load(open(a.msgs))]
    for n in notes:
        print(n)
    print("decoded", len(msgs), "messages; expected", len(want))
    ok = msgs == want and not errs
    if msgs != want:
        for i, (g, w) in enumerate(zip(msgs, want)):
            if g != w:
                print("mismatch", i, g, w)
    for e in errs[:20]:
        print("ERROR", e)
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
