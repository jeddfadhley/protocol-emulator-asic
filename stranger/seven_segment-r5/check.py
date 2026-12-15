"""Independent check of a run_handin.py trace against TASK.md (seven_segment).

    python3 stranger/seven_segment/check.py MSGS.json TRACE.txt

Rules checked: uio[7:0] starts blank (0xFF) and ends blank; every non-blank
state is exactly ~msg (lit = low), entered from blank and left to blank in one
step (no intermediate line states); show time 50,000..62,500 clocks; blank
between messages >= 12,500 clocks; messages in order, each once; end of the
last message before 99 ms (4,950,000 clocks).
"""
import json
import sys


def main(msgs_path, trace_path):
    msgs = [it["msg"] for it in json.load(open(msgs_path))]
    ch = []
    for line in open(trace_path):
        n, v = line.split()
        ch.append((int(n), int(v, 16) & 0xFF))
    # collapse to uio-only changes
    seg = []
    for n, v in ch:
        if not seg or seg[-1][1] != v:
            seg.append((n, v))
    errs = []
    if seg[0] != (0, 0xFF):
        errs.append(f"not blank at start: {seg[0]}")
    if seg[-1][1] != 0xFF:
        errs.append("not blank at the end")
    shown = []
    for i, (n, v) in enumerate(seg):
        if v == 0xFF:
            continue
        prev = seg[i - 1][1] if i else None
        nxt = seg[i + 1] if i + 1 < len(seg) else None
        if prev != 0xFF:
            errs.append(f"clock {n}: state {v:02x} not entered from blank")
        if nxt is None or nxt[1] != 0xFF:
            errs.append(f"clock {n}: state {v:02x} not left to blank")
            continue
        dur = nxt[0] - n
        if not 50_000 <= dur <= 62_500:
            errs.append(f"clock {n}: show time {dur}")
        if shown:
            gap = n - shown[-1][2]
            if gap < 12_500:
                errs.append(f"clock {n}: blank gap {gap}")
        shown.append((n, (~v) & 0xFF, nxt[0]))
    got = [m for _, m, _ in shown]
    if got != msgs:
        errs.append(f"messages differ: sent {msgs} shown {got}")
    if shown and shown[-1][2] >= 4_950_000:
        errs.append(f"last message ends at {shown[-1][2]}")
    for n, m, e in shown:
        print(f"{n:>9} .. {e:>9}  show {e - n:>6}  0x{m:02x}")
    print("OK" if not errs else "FAIL:\n  " + "\n  ".join(errs))
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
