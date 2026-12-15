"""Strict GAPQUAD-251 decoder written from TASK.md, for checking traces.

    python3 stranger/f05a/check.py MSGS.json TRACE.txt START_CLOCK [END_CLOCK]

Decodes wire 0 (bit 0) from START_CLOCK (where setup() returned) to
END_CLOCK (default: the trace's last clock + 1 + 100000 tail is already in
the trace's clock count, so pass the runner's total clocks) and compares
with the messages. Also reports the min/max of each run class, nominal
deviations, and the idle-gap lengths.
"""
import json
import sys


def runs_from_trace(path, start, end):
    ch = []
    for line in open(path):
        c, v = line.split()
        ch.append((int(c), int(v, 16) & 1))
    level = None
    for c, v in ch:
        if c <= start:
            level = v
    assert level is not None
    edges = [(c, v) for c, v in ch if start < c < end]
    runs, t, cur = [], start, level
    for c, v in edges:
        if v != cur:
            runs.append((cur, c - t))
            t, cur = c, v
    runs.append((cur, end - t))
    return runs


def cls(L):
    for k, (lo, hi) in enumerate([(30, 50), (68, 92), (106, 134), (144, 176)]):
        if lo <= L <= hi:
            return k + 1
    return None


def checksum(dibits):
    return sum((k + 1) * (d + 1) for k, d in enumerate(dibits)) % 251


def decode(runs):
    msgs, i = [], 0
    lv, L = runs[0]
    if lv != 1 or L < 400:
        raise ValueError(f"first run bad {runs[0]}")
    i = 1
    stats = {}
    while i < len(runs):
        lv, L = runs[i]
        assert lv == 0
        if cls(L) != 4:
            raise ValueError(f"run {i}: start pulse L={L}")
        stats.setdefault("start", []).append(L)
        i += 1
        dib = []
        while True:
            if i >= len(runs):
                raise ValueError("cut off after a pulse")
            lv, L = runs[i]
            assert lv == 1
            if L >= 400:
                stats.setdefault("gap", []).append(L)
                i += 1
                break
            c = cls(L)
            if c is None:
                raise ValueError(f"run {i}: high L={L} unclassified")
            stats.setdefault(f"high{c}", []).append(L)
            dib.append(c - 1)
            i += 1
            if i >= len(runs):
                raise ValueError("cut off: last run is a symbol high")
            lv, L = runs[i]
            if cls(L) != 1:
                raise ValueError(f"run {i}: closing pulse L={L}")
            stats.setdefault("close", []).append(L)
            i += 1
        m = len(dib)
        if m % 4 or m < 8 or m > 68:
            raise ValueError(f"m={m}")
        data, chk = dib[:-4], dib[-4:]
        C = chk[0] << 6 | chk[1] << 4 | chk[2] << 2 | chk[3]
        if C != checksum(data):
            raise ValueError(f"check {C} != {checksum(data)}")
        msgs.append([data[j] << 6 | data[j + 1] << 4 | data[j + 2] << 2 | data[j + 3]
                     for j in range(0, len(data), 4)])
    return msgs, stats


def main():
    items = json.load(open(sys.argv[1]))
    start = int(sys.argv[3])
    end = int(sys.argv[4])
    runs = runs_from_trace(sys.argv[2], start, end)
    msgs, stats = decode(runs)
    want = [it["msg"] for it in items]
    for k, v in sorted(stats.items()):
        print(f"{k:6s} n={len(v):4d} min={min(v)} max={max(v)}")
    print("last run:", runs[-1])
    ok = msgs == want
    print("decoded", len(msgs), "messages;", "MATCH" if ok else f"MISMATCH\n{msgs}\n{want}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
