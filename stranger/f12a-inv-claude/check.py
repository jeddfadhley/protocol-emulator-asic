"""Strict ABACUS decoder for a run_tx.py trace, written from TASK.md only.

    python3 stranger/f12a/check.py TRACE.txt SETUP_END TOTAL_CLOCKS MSGS.json

Decodes LINE (bit 0) from clock SETUP_END to TOTAL_CLOCKS (the capture),
applies the receiver procedure exactly, also requires every run to be its
nominal length (GAP >= 600), and compares with the messages.
"""
import json
import sys

WIN = {"d0": (38, 62), "d1": (63, 87), "d2": (88, 112), "d3": (113, 137),
       "SYNC": (270, 330), "CLOSE": (155, 195)}
NOM = {0: 50, 1: 75, 2: 100, 3: 125}


def runs_of(trace, start, end):
    ch = [(int(a), int(b, 16) & 1) for a, b in (l.split() for l in open(trace))]
    lvl = 0
    for n, v in ch:
        if n <= start:
            lvl = v
    edges = [(n, v) for n, v in ch if start < n < end]
    runs, t, cur = [], start, lvl
    for n, v in edges:
        if v != cur:
            runs.append((cur, n - t))
            t, cur = n, v
    runs.append((cur, end - t))
    return runs


def digit(L):
    for d in range(4):
        lo, hi = WIN[f"d{d}"]
        if lo <= L <= hi:
            return d
    raise ValueError(f"digit run of {L}")


def decode(runs, strict=True):
    out, errs = [], []
    if runs[0][0] != 0:
        return out, ["first sample is 1"]
    last = len(runs) - 1
    i = 1
    if last == 0:
        return out, []
    while True:
        def need(k):
            if k >= last:
                raise ValueError("frame cut off")
            return runs[k]
        try:
            lv, L = need(i)
            assert lv == 1
            if not WIN["SYNC"][0] <= L <= WIN["SYNC"][1]:
                raise ValueError(f"SYNC run {L}")
            if strict and L != 300:
                errs.append(f"SYNC not nominal: {L}")
            digits = []
            k = i + 1
            T = None
            while T is None or len(digits) < T:
                lv, L = need(k)
                d = digit(L)
                if strict and L != NOM[d]:
                    errs.append(f"digit not nominal: {L}")
                digits.append(d)
                if T is None:
                    T = 5 + 8 * (d + 1)
                k += 1
            lv, L = need(k)
            if not WIN["CLOSE"][0] <= L <= WIN["CLOSE"][1]:
                raise ValueError(f"CLOSE run {L}")
            if strict and L != 175:
                errs.append(f"CLOSE not nominal: {L}")
            k += 1
            lv, L = runs[k]
            if L < 500:
                raise ValueError(f"GAP {L}")
            if strict and L < 600:
                errs.append(f"GAP below nominal: {L}")
            s = 0
            for d in digits[:-4]:
                s = (5 * s + d + 1) % 256
            C = 0
            for d in digits[-4:]:
                C = C * 4 + d
            if C != s:
                raise ValueError(f"check {C} != {s}")
            N = digits[0] + 1
            vals = []
            for c in range(N):
                v = 0
                for d in digits[1 + 8 * c:9 + 8 * c]:
                    v = v * 4 + d
                vals.append(v)
            out.append(vals)
            if k == last:
                if lv == 1:
                    errs.append("capture ends high")
                return out, errs
            i = k + 1
        except ValueError as e:
            return out, errs + [str(e)]


if __name__ == "__main__":
    trace, start, end, msgs = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
    want = [it["msg"] for it in json.load(open(msgs))]
    runs = runs_of(trace, start, end)
    got, errs = decode(runs)
    print(f"{len(runs)} runs, decoded {len(got)} messages")
    for e in errs[:20]:
        print("ERROR:", e)
    ok = got == want and not errs
    if got != want:
        print("MISMATCH\n got ", got, "\n want", want)
    print("PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)
