"""Independent SIRC checker for a run_handin.py trace (written from TASK.md).

    python3 check_sirc.py MSGS.json TRACE.txt
"""
import json
import sys

CLK = 50e6
T = 600e-6 * CLK            # 30000 clocks
TOL = 0.10
PIN = 8


def expected_bits(m):
    b = m["bits"]
    out = [(m["command"] >> i) & 1 for i in range(7)]
    aw = 8 if b == 15 else 5
    out += [(m["address"] >> i) & 1 for i in range(aw)]
    if b == 20:
        out += [(m["extended"] >> i) & 1 for i in range(8)]
    assert len(out) == b
    return out


def ok(length, nominal):
    return abs(length - nominal) <= TOL * nominal


def main(msgs_path, trace_path):
    msgs = [it["msg"] for it in json.load(open(msgs_path))]
    changes = []
    for line in open(trace_path):
        n, v = line.split()
        changes.append((int(n), int(v, 16) >> PIN & 1))
    # collapse to pin-8 edges
    edges = []
    for n, lv in changes:
        if not edges or edges[-1][1] != lv:
            edges.append((n, lv))
    end = changes[-1][0]          # last change; real end is later, but the line must be high
    problems = []
    if edges[0][1] != 0 or edges[0][0] != 0:
        problems.append("pin does not start low at clock 0 (reset level)")
    runs = []                     # (level, start, length); last run open
    for i, (n, lv) in enumerate(edges):
        ln = edges[i + 1][0] - n if i + 1 < len(edges) else None
        runs.append((lv, n, ln))
    if runs[0][2] is not None and runs[0][2] > 50_000:
        problems.append(f"reset low run {runs[0][2]} clocks > 1 ms")
    if runs[-1][0] != 1:
        problems.append("line not high at end of recording")
    frames = []
    i = 1
    while i < len(runs):
        lv, s, ln = runs[i]
        if lv == 1:
            i += 1
            continue
        if not ok(ln, 4 * T):
            problems.append(f"clock {s}: low run {ln} is not a start mark")
            i += 1
            continue
        sp = runs[i + 1]
        if not ok(sp[2], T):
            problems.append(f"clock {s}: start space {sp[2]}")
        bits, marks, spaces = [], [], [ln, sp[2]]
        j = i + 2
        while j < len(runs):
            mk = runs[j]
            assert mk[0] == 0
            if ok(mk[2], T):
                bits.append(0)
            elif ok(mk[2], 2 * T):
                bits.append(1)
            else:
                problems.append(f"clock {mk[1]}: bad bit mark {mk[2]}")
                bits.append(None)
            marks.append(mk[2])
            hs = runs[j + 1]
            j += 2
            if hs[2] is None or hs[2] > 2 * T:
                break                     # frame over
            spaces.append(hs[2])
            if not ok(hs[2], T):
                problems.append(f"clock {hs[1]}: bad space {hs[2]}")
        frames.append((s, bits, marks, spaces))
        i = j
    if len(frames) != len(msgs):
        problems.append(f"{len(frames)} frames for {len(msgs)} messages")
    for k, (fr, m) in enumerate(zip(frames, msgs)):
        if fr[1] != expected_bits(m):
            problems.append(f"frame {k}: bits {fr[1]} != {expected_bits(m)}")
    for k in range(1, len(frames)):
        d = frames[k][0] - frames[k - 1][0]
        if d < 0.9 * 45e-3 * CLK:
            problems.append(f"frame {k}: {d / CLK * 1e3:.2f} ms after the previous start")
    allm = [x for f in frames for x in f[2]]
    alls = [x for f in frames for x in f[3]]
    print(f"{len(frames)} frames; last edge at clock {end}")
    print("start marks:", sorted({f[3][0] for f in frames}), "start spaces:", sorted({f[3][1] for f in frames}))
    print("bit marks:", sorted(set(allm)), "spaces:", sorted(set(alls[0:]) - {f[3][0] for f in frames}))
    print("periods ms:", [round((frames[k][0] - frames[k - 1][0]) / CLK * 1e3, 3) for k in range(1, len(frames))])
    print("first frame starts at clock", frames[0][0] if frames else None, "reset low run", runs[0][2])
    print("PROBLEMS:" if problems else "ALL OK", *problems, sep="\n  ")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
