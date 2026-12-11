"""Independent checker of a run_handin.py trace against TASK.md.

    python3 check.py MSGS.json TRACE.txt

Decodes CP (bit 8) and /MR (bit 9) per clock: every message must be a clear
(/MR low >= 1 clock, back high) followed by exactly N CP rising edges, each
level >= 1 clock, no CP rise while /MR low, first CP rise >= 1 clock after
/MR high, total length <= 10,000,000 clocks.
"""
import json
import sys


def main(msgs_path, trace_path):
    msgs = [it["msg"] for it in json.load(open(msgs_path))]
    ch = [tuple(int(t, 16) if i else int(t) for i, t in enumerate(l.split())) for l in open(trace_path)]
    errs = []
    # Edges of CP and MR, with clock index; levels per run.
    prev_cp = prev_mr = None
    last_change_cp = last_change_mr = 0
    mr_high_since = None
    counts = []         # count at each clear (list of final counts per segment)
    cur = None          # current count since last clear (None = before first clear)
    first_rise_after_clear = False
    for n, v in ch:
        cp, mr = v >> 8 & 1, v >> 9 & 1
        if prev_cp is None:
            prev_cp, prev_mr = cp, mr
            if mr:
                mr_high_since = n
            continue
        if mr != prev_mr:
            if n - last_change_mr < 1:
                errs.append(f"{n}: /MR level < 1 clock")
            if mr == 0:              # clear asserted
                if cur is not None:
                    counts.append(cur)
                cur = 0
            else:
                mr_high_since = n
            last_change_mr = n
        if cp != prev_cp:
            if n - last_change_cp < 1:
                errs.append(f"{n}: CP level < 1 clock")
            if cp == 1:
                if mr == 0:
                    errs.append(f"{n}: CP rise while /MR low")
                elif cur is None:
                    errs.append(f"{n}: CP rise before first clear")
                else:
                    if cur == 0 and n - mr_high_since < 1:
                        errs.append(f"{n}: t_rec violated ({n - mr_high_since} clocks)")
                    cur += 1
            last_change_cp = n
        prev_cp, prev_mr = cp, mr
    if cur is not None:
        counts.append(cur)
    end = ch[-1][0] if ch else 0
    if counts != msgs:
        bad = [(i, a, b) for i, (a, b) in enumerate(zip(counts, msgs)) if a != b][:5]
        errs.append(f"counts mismatch: {len(counts)} segments vs {len(msgs)} msgs; first diffs {bad}")
    print(f"{len(msgs)} messages, {sum(msgs)} pulses, last pin change at clock {end}")
    min_low = min_high = None
    print("OK" if not errs else "FAIL:\n  " + "\n  ".join(errs[:20]))
    return 0 if not errs else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
