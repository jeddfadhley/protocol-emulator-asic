"""Independent checker of an NEC (extended) trace against TASK.md's limits.

    python3 check_nec.py MSGS.json TRACE.txt

Reads the run_handin.py trace (pin 8 = bit 8), splits it into marks (low) and
spaces (high), decodes data frames and repeat codes, checks every duration at
+-5 %, the 108 ms cycle rules, the idle-before-first-leader rule, and compares
the decoded (address, command, repeats) with the messages.
"""
import json
import sys

CLK = 20e-9
T = 562.5e-6
TOL = 0.05


def near(d, ref):
    return abs(d - ref) <= TOL * ref


def main(msgs_path, trace_path):
    msgs = [it["msg"] for it in json.load(open(msgs_path))]
    ch = []
    for line in open(trace_path):
        n, v = line.split()
        ch.append((int(n), int(v, 16) >> 8 & 1))
    # collapse to level runs
    runs, last = [], None
    for n, lv in ch:
        if lv != last:
            runs.append([n, lv])
            last = lv
    end = int(open(trace_path).read().split()[-2])  # last change; tail after it
    errs = []
    if runs[-1][1] != 1:
        errs.append("line not high at the end")
    # marks: (start, end) sample indices
    marks = []
    for i, (n, lv) in enumerate(runs):
        if lv == 0 and i > 0:          # a low level from reset, before setup raises it, is not a mark
            e = runs[i + 1][0] if i + 1 < len(runs) else None
            marks.append((n, e))
    if marks and marks[-1][1] is None:
        errs.append("ends in a mark")
        marks.pop()
    # first high level start
    first_high = next(n for n, lv in runs if lv == 1)
    i, tx = 0, []
    while i < len(marks):
        s, e = marks[i]
        dm = (e - s) * CLK
        if not near(dm, 16 * T):
            errs.append(f"mark at {s}: {dm*1e3:.4f} ms, expected leader")
            i += 1
            continue
        sp = (marks[i + 1][0] - e) * CLK if i + 1 < len(marks) else None
        if sp is not None and near(sp, 8 * T):
            # data frame: 32 bits + stop
            bits, j = [], i + 1
            for k in range(33):
                if j >= len(marks):
                    errs.append(f"frame at {s}: truncated")
                    break
                ms, me = marks[j]
                if not near((me - ms) * CLK, T):
                    errs.append(f"frame at {s}: mark {k} is {(me-ms)*CLK*1e6:.2f} us")
                if k < 32:
                    gap = (marks[j + 1][0] - me) * CLK
                    if near(gap, T):
                        bits.append(0)
                    elif near(gap, 3 * T):
                        bits.append(1)
                    else:
                        errs.append(f"frame at {s}: bit {k} space {gap*1e6:.2f} us")
                        bits.append(None)
                j += 1
            val = [sum((b or 0) << q for q, b in enumerate(bits[8 * y:8 * y + 8])) for y in range(4)]
            if val[3] != (~val[2] & 0xFF):
                errs.append(f"frame at {s}: check byte {val[3]:02x} != ~{val[2]:02x}")
            tx.append(("D", s, val[0] | val[1] << 8, val[2]))
            i = j
        elif sp is not None and near(sp, 4 * T):
            ms, me = marks[i + 1]
            if not near((me - ms) * CLK, T):
                errs.append(f"repeat at {s}: stop mark {(me-ms)*CLK*1e6:.2f} us")
            tx.append(("R", s))
            i += 2
        else:
            errs.append(f"leader at {s}: bad space {sp}")
            i += 1
    # cycle rules
    if tx and (tx[0][1] - first_high) * CLK < 10e-3:
        errs.append(f"only {(tx[0][1]-first_high)*CLK*1e3:.2f} ms high before the first leader")
    period = []
    for a, b in zip(tx, tx[1:]):
        d = (b[1] - a[1]) * CLK
        period.append((b[0], d))
        if b[0] == "R" and not near(d, 0.108):
            errs.append(f"repeat at {b[1]}: {d*1e3:.4f} ms after previous start")
        if b[0] == "D" and d < 0.108 * (1 - TOL):
            errs.append(f"frame at {b[1]}: {d*1e3:.4f} ms after previous start")
    # decode messages
    got = []
    for t in tx:
        if t[0] == "D":
            got.append({"address": t[2], "command": t[3], "repeats": 0})
        elif got:
            got[-1]["repeats"] += 1
        else:
            errs.append("repeat before any frame")
    want = [{k: int(m[k]) for k in ("address", "command", "repeats")} for m in msgs]
    if got != want:
        errs.append(f"decoded {got}\n expected {want}")
    print(f"{len(tx)} transmissions; periods (ms): "
          + ", ".join(f"{k}{d*1e3:.3f}" for k, d in period))
    # every distinct mark/space duration seen, in clocks
    durs = {}
    for k in range(1, len(runs) - 1):
        d = runs[k + 1][0] - runs[k][0]
        if d < 600_000:  # leave out the idle gaps (> 12 ms)
            durs.setdefault(("mark" if runs[k][1] == 0 else "space", d), 0)
            durs[("mark" if runs[k][1] == 0 else "space", d)] += 1
    for (kind, d), cnt in sorted(durs.items()):
        print(f"  {kind:5s} {d:7d} clocks = {d*CLK*1e6:9.2f} us  x{cnt}")
    print(f"first leader at clock {tx[0][1] if tx else None}, high since {first_high}")
    print("OK" if not errs else "ERRORS:\n" + "\n".join(errs))
    return 0 if not errs else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
