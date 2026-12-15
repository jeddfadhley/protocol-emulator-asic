"""Strict STAIRWALK decoder written from TASK.md, for checking traces.

    python3 decode.py TRACE.txt START END [EXPECTED.json]

TRACE from run_tx.py --trace; START = clock setup() returned; END = total clocks.
Prints decoded messages, every error, and the timing spread seen.
"""
import json
import sys


def decode(changes, start, end):
    errs = []
    # sample value of wires 0,1 at each clock from start
    level = None
    events = []          # (t, wire, new level)
    prev = None
    for n, v in changes:
        v &= 3
        if n <= start:
            prev = v
            continue
        if prev is None:
            prev = 0
        diff = prev ^ v
        if diff == 3:
            errs.append(f"both wires change at t={n - start}")
        for w in (0, 1):
            if diff >> w & 1:
                events.append((n - start, w, v >> w & 1))
        prev = v
    first = None
    for n, v in changes:
        if n <= start:
            first = v & 3
    if first is None:
        first = 0
    if first in (0, 3):
        errs.append("first sample not at rest")
    length = end - start
    if events and length - events[-1][0] < 400:
        errs.append("message cut off")
    # split
    groups, cur = [], []
    for e in events:
        if cur and e[0] - cur[-1][0] >= 400:
            groups.append(cur)
            cur = []
        cur.append(e)
    if cur:
        groups.append(cur)
    msgs, stats = [], {"short": [], "long": [], "rest": [], "gap": []}
    for i in range(1, len(groups)):
        stats["gap"].append(groups[i][0][0] - groups[i - 1][-1][0])
    for gi, g in enumerate(groups):
        lv = [first & 1, first >> 1 & 1]
        state = list(lv)
        ok = True
        exc = []
        for e in g:
            state[e[1]] = e[2]
        if state != lv:
            errs.append(f"msg {gi}: wires not back at rest levels")
            ok = False
        if len(g) % 2:
            errs.append(f"msg {gi}: odd events")
            continue
        state = list(lv)
        for j in range(0, len(g), 2):
            a, b = g[j], g[j + 1]
            h0 = sum(state)
            if h0 != 1:
                errs.append(f"msg {gi}: outbound not from height 1")
                ok = False
            state[a[1]] = a[2]
            up = a[2] == 1
            state[b[1]] = b[2]
            if sum(state) != 1:
                errs.append(f"msg {gi}: return not to height 1")
                ok = False
            cross = a[1] != b[1]
            dw = b[0] - a[0]
            if 42 <= dw <= 58:
                kind = "S"
                stats["short"].append(dw)
            elif 138 <= dw <= 162:
                kind = "L"
                stats["long"].append(dw)
            else:
                errs.append(f"msg {gi}: dwell {dw} at {a[0]}")
                ok = False
                kind = "?"
            if j + 2 < len(g):
                r = g[j + 2][0] - b[0]
                stats["rest"].append(r)
                if not 42 <= r <= 58:
                    errs.append(f"msg {gi}: rest {r} at {b[0]}")
                    ok = False
            exc.append((kind, up, cross))
        if len(exc) < 2 or exc[0][0] != "L" or exc[-1][0] != "L" or any(k != "S" for k, _, _ in exc[1:-1]):
            errs.append(f"msg {gi}: long/short pattern wrong")
            continue
        if not (exc[0][1] and not exc[0][2]):
            errs.append(f"msg {gi}: OPEN not up pulse")
            ok = False
        if exc[-1][1]:
            errs.append(f"msg {gi}: CLOSE not down")
            ok = False
        data = exc[1:-1]
        if len(data) % 4 or not 8 <= len(data) <= 64:
            errs.append(f"msg {gi}: {len(data)} data excursions")
            continue
        bs = []
        for k in range(0, len(data), 4):
            b = 0
            for _, up, cross in data[k:k + 4]:
                b = b << 2 | int(up) << 1 | int(cross)
            bs.append(b)
        body, K = bs[:-1], bs[-1]
        want = (17 * len(body) + sum((k + 1) * x for k, x in enumerate(body))) % 256
        if K != want:
            errs.append(f"msg {gi}: K {K} != {want}")
            ok = False
        if ok:
            msgs.append(body)
    return msgs, errs, stats


def main():
    path, start, end = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    changes = []
    for line in open(path):
        n, v = line.split()
        changes.append((int(n), int(v, 16)))
    msgs, errs, stats = decode(changes, start, end)
    print("decoded:", msgs)
    print("errors:", errs or "none")
    for k, v in stats.items():
        if v:
            print(f"{k}: min {min(v)} max {max(v)} n {len(v)}")
    if len(sys.argv) > 4:
        exp = [it["msg"] for it in json.load(open(sys.argv[4]))]
        print("MATCH" if exp == msgs and not errs else "MISMATCH")
        return 0 if exp == msgs and not errs else 1
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
