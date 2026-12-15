"""Strict SEESAW decoder written from TASK.md, for checking run_tx.py traces.

    python3 stranger/f14b/check.py MSGS.json TRACE.txt SETUP_END [--tail N]

Rebuilds the per-sample capture from the change list (from SETUP_END to the
end of the trace + tail), reads it as runs of v = A + 2*B, applies every
error rule of the spec, and compares the decoded messages with MSGS.json.
Also prints the min/max run length seen for each class.
"""
import json
import sys


def rotl(c):
    return ((c << 1) | (c >> 7)) & 255


def check_byte(data):
    c = len(data)
    for b in data:
        c = rotl(c) ^ b
    return c


def runs_from_trace(path, start, end):
    ch = []
    for line in open(path):
        n, v = line.split()
        ch.append((int(n), int(v, 16) & 3))
    # value at clock `start`
    cur = 0
    i = 0
    while i < len(ch) and ch[i][0] <= start:
        cur = ch[i][1]
        i += 1
    runs = []
    t, v = start, cur
    for n, nv in ch[i:]:
        if n >= end:
            break
        if nv != v:
            runs.append((v, n - t))
            t, v = n, nv
    runs.append((v, end - t))
    return runs


SYM = [(35, 85), (110, 160), (185, 235), (260, 310)]


def decode(runs):
    errs, msgs, stats = [], [], {}
    if not runs:
        return msgs, errs, stats
    if runs[0][0] != 0:
        errs.append("first run not idle")
        return msgs, errs, stats
    if len(runs) == 1:
        return msgs, errs, stats
    if runs[-1][0] != 0 or runs[-1][1] < 1500:
        errs.append("last run not E (cut off)")
    body = runs[1:]
    pulses, syms = [], []
    prev_pulse = False
    for k, (v, n) in enumerate(body):
        last = k == len(body) - 1
        if v == 3:
            errs.append(f"run {k}: v=3")
            continue
        if v in (1, 2):
            stats.setdefault("pulse", []).append(n)
            if not 25 <= n <= 55:
                errs.append(f"run {k}: pulse length {n}")
            if prev_pulse:
                errs.append(f"run {k}: pulse after pulse")
            prev_pulse = True
            pulses.append(v)
            continue
        prev_pulse = False
        if n >= 1500:
            stats.setdefault("E", []).append(n)
            # end of message
            if len(syms) % 4 or not 8 <= len(syms) <= 68:
                errs.append(f"message {len(msgs)}: {len(syms)} symbols")
            for i, p in enumerate(pulses):
                if p != (1 if i % 2 == 0 else 2):
                    errs.append(f"message {len(msgs)}: pulse {i} on wrong wire")
            if len(pulses) != len(syms) + 1:
                errs.append(f"message {len(msgs)}: {len(pulses)} pulses for {len(syms)} gaps")
            by = []
            for j in range(0, len(syms) - len(syms) % 4, 4):
                s = syms[j:j + 4]
                by.append(s[0] << 6 | s[1] << 4 | s[2] << 2 | s[3])
            if by:
                if check_byte(by[:-1]) != by[-1]:
                    errs.append(f"message {len(msgs)}: bad check")
                msgs.append(by[:-1])
            pulses, syms = [], []
            continue
        if last:
            continue
        for s, (lo, hi) in enumerate(SYM):
            if lo <= n <= hi:
                stats.setdefault(f"sym{s}", []).append(n)
                syms.append(s)
                break
        else:
            errs.append(f"run {k}: gap length {n}")
    if pulses or syms:
        errs.append("unfinished message at end")
    return msgs, errs, stats


def main():
    a = sys.argv[1:]
    tail = 100_000
    items = json.load(open(a[0]))
    want = [it["msg"] for it in items]
    start = int(a[2])
    last = max(int(l.split()[0]) for l in open(a[1]))
    # the run ends tail clocks after finish; the trace's last change is
    # before that. Use the runner's total clock count if given.
    end = int(a[3]) if len(a) > 3 else last + 1500 + 1
    runs = runs_from_trace(a[1], start, end)
    msgs, errs, stats = decode(runs)
    for k, v in sorted(stats.items()):
        print(f"{k:6s} n={len(v):5d} min={min(v)} max={max(v)}")
    print("errors:", errs[:10] if errs else "none")
    ok = not errs and msgs == want
    print("decoded == sent:", msgs == want, f"({len(msgs)} of {len(want)})")
    if msgs != want:
        for i, (x, y) in enumerate(zip(msgs, want)):
            if x != y:
                print(" first diff at", i, x, y)
                break
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
