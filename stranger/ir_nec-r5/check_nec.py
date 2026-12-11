"""My own NEC checker (written from TASK.md), for traces of run_handin.py --trace.

    python3 stranger/ir_nec/check_nec.py MSGS.json TRACE.txt
"""
import json
import sys

CLK = 50e6
US = CLK / 1e6
PIN = 8


def tol(nom_us):
    return nom_us * 0.05 + 26.3


def main(msgs_path, trace_path):
    msgs = [it["msg"] for it in json.load(open(msgs_path))]
    ch = []
    for line in open(trace_path):
        n, v = line.split()
        ch.append((int(n), int(v, 16) >> PIN & 1))
    lev, edges = 0, []                   # (clock, new level) for pin changes
    for n, b in ch:
        if b != lev:
            edges.append((n, b))
            lev = b
    errs = []
    if ch and ch[-1][1] != 0:
        errs.append("LED high at end")
    rises = [n for n, b in edges if b == 1]
    falls = [n for n, b in edges if b == 0]
    # high time
    for r, f in zip(rises, falls):
        if f - r > 1382:
            errs.append(f"high too long at {r}: {f - r}")
    # group into marks
    marks = []
    cur = [rises[0]]
    for i in range(1, len(rises)):
        gap_low = rises[i] - falls[i - 1]
        if gap_low > 80 * US:
            marks.append(cur)
            cur = [rises[i]]
        else:
            cur.append(rises[i])
    marks.append(cur)
    periods = []
    for m in marks:
        for a, b in zip(m, m[1:]):
            p = b - a
            periods.append(p)
            if not 1250 <= p <= 1382:
                errs.append(f"carrier period {p} at {a}")
    per = sum(periods) / len(periods)
    print(f"{len(marks)} marks, carrier periods {min(periods)}..{max(periods)} clocks, "
          f"high {min(f - r for r, f in zip(rises, falls))}..{max(f - r for r, f in zip(rises, falls))}")
    M = [(m[0], m[-1] + per) for m in marks]      # (start, end) clocks

    def chk(what, clocks, nom):
        us = clocks / US
        if abs(us - nom) > tol(nom):
            errs.append(f"{what}: {us:.1f} us, nominal {nom}")
        return us

    stats = {}

    def note(k, us):
        stats.setdefault(k, []).append(us)

    i = 0
    decoded = []
    starts = []                                   # (kind, start clock)
    while i < len(M):
        s, e = M[i]
        L = (e - s) / US
        if abs(L - 9000) > tol(9000):
            errs.append(f"mark {i} at {s}: {L:.1f} us, expected a 9 ms leader")
            i += 1
            continue
        note("leader", L)
        sp = (M[i + 1][0] - e) / US
        if abs(sp - 4500) <= tol(4500):        # frame
            note("hdr space", sp)
            bits = []
            j = i + 1
            for k in range(32):
                ms, me = M[j]
                note("bit mark", chk(f"bit {k} mark", me - ms, 562.5))
                sp = (M[j + 1][0] - me) / US
                if abs(sp - 562.5) <= tol(562.5):
                    bits.append(0)
                    note("space0", sp)
                elif abs(sp - 1687.5) <= tol(1687.5):
                    bits.append(1)
                    note("space1", sp)
                else:
                    errs.append(f"bit {k} space {sp:.1f} us")
                    bits.append(None)
                j += 1
            ms, me = M[j]
            note("stop mark", chk("stop mark", me - ms, 562.5))
            by = [sum(bits[8 * q + t] << t for t in range(8)) for q in range(4)]
            if by[0] ^ by[1] != 0xFF or by[2] ^ by[3] != 0xFF:
                errs.append(f"inverse mismatch {by}")
            decoded.append({"address": by[0], "command": by[2], "repeats": 0})
            starts.append(("F", s))
            i = j + 1
        elif abs(sp - 2250) <= tol(2250):
            note("rep space", sp)
            ms, me = M[i + 1]
            note("rep mark", chk("repeat mark", me - ms, 562.5))
            if not decoded:
                errs.append("repeat before any frame")
            else:
                decoded[-1]["repeats"] += 1
            starts.append(("R", s))
            i += 2
        else:
            errs.append(f"space after leader {sp:.1f} us")
            i += 1
    for (k0, s0), (k1, s1) in zip(starts, starts[1:]):
        d = (s1 - s0) / US / 1000
        note("cycle->" + k1, d)
        if k1 == "R" and abs(d - 108) > 5.4:
            errs.append(f"repeat cycle {d:.3f} ms")
        if k1 == "F" and d < 108 * 0.95:
            errs.append(f"frame cycle {d:.3f} ms")
    for k, v in stats.items():
        print(f"  {k:14s} n={len(v):4d} min {min(v):10.3f} max {max(v):10.3f}")
    if decoded != msgs:
        errs.append(f"decoded {decoded} != sent {msgs}")
    print(f"decoded {len(decoded)} messages")
    print("OK" if not errs else "ERRORS:\n  " + "\n  ".join(errs[:30]))
    return 0 if not errs else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
