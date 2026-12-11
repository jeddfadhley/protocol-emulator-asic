"""Check a run_handin.py trace against TASK.md's STEP/DIR rules.

    python3 check.py MSGS.json TRACE.txt
Decodes STEP (bit 8) and DIR (bit 9) from the pin-change trace and checks:
pulse count per direction sequence, high/low/period limits, DIR setup/hold,
STEP low at the end, and the running position.
"""
import json
import sys


def main(msgs_path, trace_path):
    msgs = [it["msg"] for it in json.load(open(msgs_path))]
    ch = [(int(a), int(b, 16)) for a, b in (l.split() for l in open(trace_path))]
    end = ch[-1][0]
    rises, falls, dir_changes = [], [], []
    step = dirv = None
    for t, v in ch:
        s, d = v >> 8 & 1, v >> 9 & 1
        if step is not None:
            if s and not step:
                rises.append((t, d))
            if step and not s:
                falls.append(t)
            if d != dirv:
                dir_changes.append(t)
        elif s:
            print("STEP high at start")
        step, dirv = s, d
    errs = []
    # expected sequence of DIR levels per rising edge
    exp = []
    for n in msgs:
        exp += [1 if n > 0 else 0] * abs(n)
    got = [d for _, d in rises]
    if got != exp:
        errs.append(f"pulse sequence mismatch: {len(got)} edges vs {len(exp)} expected")
    pos = sum(1 if d else -1 for d in got)
    if pos != sum(msgs):
        errs.append(f"position {pos} != {sum(msgs)}")
    for i, (r, _) in enumerate(rises):
        f = next((x for x in falls if x > r), None)
        if f is None:
            errs.append(f"pulse {i} never falls")
            continue
        if f - r < 95:
            errs.append(f"pulse {i} high {f - r}")
        if i + 1 < len(rises):
            nr = rises[i + 1][0]
            if nr - f < 95:
                errs.append(f"pulse {i} low {nr - f}")
            if nr - r < 200:
                errs.append(f"pulse {i} period {nr - r}")
        for dc in dir_changes:
            if r - 33 < dc <= r + 33:
                errs.append(f"DIR change at {dc} near rise {r}")
    if step:
        errs.append("STEP high at end")
    hi = [f - r for (r, _), f in zip(rises, falls)]
    per = [b[0] - a[0] for a, b in zip(rises, rises[1:])]
    lo = [rises[i + 1][0] - falls[i] for i in range(len(rises) - 1)]
    print(f"{len(rises)} rises, {len(dir_changes)} DIR changes, trace end {end}")
    if rises:
        print(f"high {min(hi)}..{max(hi)}  low {min(lo, default=0)}..{max(lo, default=0)}"
              f"  period {min(per, default=0)}..{max(per, default=0)}  clocks")
        dmin = min((abs(r - dc) for r, _ in rises for dc in dir_changes), default=None)
        print(f"closest DIR change to a rise: {dmin} clocks")
        span = falls[-1] - rises[0][0]
        print(f"first rise..last fall: {span} clocks; at 100 kHz: {len(rises) * 500}")
    print("OK" if not errs else "ERRORS:\n  " + "\n  ".join(errs[:20]))
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
