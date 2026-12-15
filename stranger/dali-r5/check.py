"""Independent check of a run_handin.py trace against TASK.md (DALI forward frames).

    python3 stranger/dali/check.py MSGS.json TRACE.txt
"""
import json
import sys

CLK_US = 0.02
HALF = (400.0, 433.3)
DOUBLE = (800.0, 866.7)


def main(msgs_path, trace_path):
    msgs = [it["msg"] for it in json.load(open(msgs_path))]
    ch = []
    end = 0
    for line in open(trace_path):
        n, v = line.split()
        n, lv = int(n), (int(v, 16) >> 8) & 1
        if not ch or ch[-1][1] != lv:
            ch.append((n, lv))
        end = int(n)
    errs = []
    # level runs (start clock, level, length in us); the last run is to trace end
    with open(trace_path) as f:
        lines = f.read().split()
    total = int(lines[-2])  # last change; real end is unknown, use tail separately
    runs = []
    for i, (n, lv) in enumerate(ch):
        nxt = ch[i + 1][0] if i + 1 < len(ch) else None
        runs.append((n, lv, None if nxt is None else (nxt - n) * CLK_US))
    # skip reset-time low before setup sets the line high
    i = 0
    while i < len(runs) and runs[i][1] == 0 and runs[i][0] == 0:
        i += 1
    frames, cur, started = [], None, False
    first_fall = None
    for k in range(i, len(runs)):
        n, lv, dur = runs[k]
        if lv == 1:
            if dur is None or dur > 1000.0:
                if cur is not None:
                    frames.append(cur)
                    cur = None
                continue
            if cur is None:
                errs.append(f"high run of {dur} us at {n} outside a frame")
            cur["levels"].append((1, dur))
        else:
            if dur is None or dur > DOUBLE[1]:
                errs.append(f"low too long {dur} us at clock {n}")
            if cur is None:
                cur = {"start": n, "levels": []}
                # idle before this frame
                prev = runs[k - 1] if k > 0 else None
                idle = prev[2] if prev else None
                if idle is None or idle < (2400.0 if not frames else 13500.0):
                    errs.append(f"idle before frame at {n} only {idle} us")
            cur["levels"].append((0, dur))
    if cur is not None:
        frames.append(cur)
    # tail after last frame
    last = runs[-1]
    if last[1] != 1:
        errs.append("line not idle high at end")
    # decode
    got = []
    for fr in frames:
        halves = []
        for lv, dur in fr["levels"]:
            if HALF[0] <= dur <= HALF[1]:
                halves.append(lv)
            elif DOUBLE[0] <= dur <= DOUBLE[1]:
                halves += [lv, lv]
            else:
                errs.append(f"bad level length {dur} us (level {lv}) in frame at {fr['start']}")
        if len(halves) % 2 == 1:
            halves.append(1)  # final high half merges into idle
        bits = []
        for a, b in zip(halves[0::2], halves[1::2]):
            if (a, b) == (0, 1):
                bits.append(1)
            elif (a, b) == (1, 0):
                bits.append(0)
            else:
                errs.append(f"code violation in frame at {fr['start']}")
                bits.append(None)
        if len(bits) != 17 or bits[0] != 1:
            errs.append(f"frame at {fr['start']}: {len(bits)} bits, start {bits[:1]}")
            got.append(None)
            continue
        val = int("".join(str(b) for b in bits[1:]), 2)
        got.append((val >> 8, val & 0xFF))
    exp = [(m["address"], m["data"]) for m in msgs]
    print("frames:", len(frames), "expected:", len(exp))
    for g, e in zip(got, exp):
        print(" ", g, "OK" if g == e else f"!= {e}")
    if got != exp:
        errs.append("decoded frames differ from messages")
    for e in errs:
        print("ERROR", e)
    print("PASS" if not errs else "FAIL")
    return 0 if not errs else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
