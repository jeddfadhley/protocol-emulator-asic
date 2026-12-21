"""Strict capture decoder, from TASK.md "Errors", step by step. samples: 0/1 list."""
import itertools


def cls(n):
    for k in range(5):
        if abs(n - 100 - 60 * k) <= 20:
            return k
    return None


def digits(runs):
    kp, out = 0, []
    for n in runs:
        k = cls(n)
        if k is None or k == kp:
            return None
        out.append((k - kp - 1) % 5)
        kp = k
    return out


def num(ds):
    v = 0
    for d in ds:
        v = v * 4 + d
    return v


def ask(runs):
    """(state, request, try, received C)"""
    if len(runs) not in range(12, 37, 4):
        return "malformed", None, None, None
    ds = digits(runs)
    if ds is None:
        return "malformed", None, None, None
    c = 1
    for d in ds[:-5]:
        c = (c * 37 + d + 1) % 1021
    C = num(ds[-5:])
    if c != C:
        return "bad-check", None, None, C
    if ds[0] == 3:
        return "malformed", None, None, None
    body = ds[3:-5]
    return "good", {"tag": num(ds[1:3]), "data": [num(body[i:i + 4]) for i in range(0, len(body), 4)]}, ds[0], C


def decode(samples):
    prob, ex, gaps = [], [], []
    if all(samples):
        return [], [], []
    if samples[0] == 0:
        prob.append("start-low")
    rl = [(v, len(list(g))) for v, g in itertools.groupby(samples)]
    bursts, i, g, first = [], 0, 0, True          # (gap, runs, cut, starts the capture)
    while i < len(rl):
        if rl[i][0] == 1:
            g = rl[i][1]
            i += 1
            continue
        j, runs = i, []
        while j < len(rl) and not (rl[j][0] == 1 and rl[j][1] >= 600):
            runs.append(rl[j][1])
            j += 1
        bursts.append((g, runs, j == len(rl), i == 0))
        i = j
    k, V, won, open_, prev, C = 0, None, False, False, None, None
    asks = 0
    for g, runs, cut, at0 in bursts:
        if cut:
            prob.append("cut")
            if len(runs) == 1:
                return ex, prob, gaps
        if abs(runs[0] - 500) <= 35 and not at0:
            if asks:
                k = 0 if won or k == 2 else k + 1
            won = False
            if prev is not None:
                if g < (8000 if prev == "ask" else 2000):
                    prob.append("gap-short")
                if k > 0 and g > 16000:
                    prob.append("retry-late")
            st, req, tr, C = ("malformed", None, None, None) if cut else ask(runs[1:])
            if st == "malformed" and not cut:
                prob.append("malformed")
            if st == "good":
                if tr != k:
                    prob.append("try-order")
                    k = tr
                elif k > 0 and V is not None and V != req:
                    prob.append("repeat-differs")
                V = req
            elif k == 0:
                V = None
            ex.append({"state": st, "request": req, "try": tr, "reply": None})
            open_ = True
            asks += 1
            prev = "ask"
            continue
        prev = "other"
        if not open_:
            prob.append("stray")
            continue
        open_ = False
        e, n0 = ex[-1], len(prob)
        e["reply"] = {"kind": "bad"}
        if e["state"] == "malformed":
            prob.append("unallowed")
            continue
        gaps.append(g)
        if g < 1000:
            prob.append("early")
        if g > 5000:
            prob.append("late")
        if cut:
            continue
        ds = digits(runs[1:])
        if abs(runs[0] - 900) <= 35 and ds == [3, 1, 2, 0]:
            e["reply"] = {"kind": "no"}
            if e["state"] == "good":
                prob.append("unallowed")
        elif abs(runs[0] - 700) <= 35 and ds is not None and len(ds) == 10:
            r = C
            for d in ds[:6]:
                r = (r * 37 + d + 1) % 251
            if r != num(ds[6:]):
                prob.append("reply-check")
            else:
                total = num(ds[:6])
                e["reply"] = {"kind": "yes", "total": total}
                if e["state"] == "bad-check":
                    prob.append("unallowed")
                elif total != sum(e["request"]["data"]):
                    prob.append("wrong-total")
            won = len(prob) == n0
        else:
            prob.append("malformed")
    if not bursts[-1][2]:
        h = rl[-1][1]
        if prev == "ask" and h <= 5000:
            prob.append("cut")
        if ex and not won and k < 2 and h > 16000:
            prob.append("retry-late")
    return ex, prob, gaps


def from_edges(edges, end):
    """Samples from a list of edge positions, LINE high from 0."""
    out, v = [], 1
    for e in edges:
        out += [v] * (e - len(out))
        v ^= 1
    return out + [v] * (end - len(out))


if __name__ == "__main__":
    A = "3000 3500 3660 4000 4160 4260 4420 4760 4860 5020 5240 5580 5860 6020 6360 6460 6800 6960 9460 10160 10320 10540 10700 10920 11080 11180 11340 11440 11720 11820"
    B = "3000 3500 3660 4000 4160 4260 4480 4580 4740 4960 5240 5340 5680 5900 6000 6160 6260 6480 8980 9880 10220 10380 10720 10820 13820 14320 14540 14640 14860 15020 15240 15340 15500 15720 16000 16100 16440 16660 16940 17160 17320 17600 20100 20800 20960 21180 21340 21560 21720 21820 22160 22440 22780 23060"
    for s, end in ((A, 20000), (B, 31000)):
        print(decode(from_edges(list(map(int, s.split())), end)))
