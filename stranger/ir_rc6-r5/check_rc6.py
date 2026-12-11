"""Independent checker for an RC-6 mode 0 envelope trace (written from TASK.md).

    python3 stranger/ir_rc6/check_rc6.py MSGS.json TRACE.txt

Reads the run_handin.py trace (pin 8 = bit 8), splits it into frames,
decodes each from its marks and spaces only (no knowledge of the firmware),
and checks every limit TASK.md lists. Exit 0 if all is well.
"""
import json
import sys

CLK = 50e6
T = 16 / 36e3 * CLK          # 22222.2 clocks
TOL = 0.10


def runs(trace, bit=8):
    pts = []
    last = None
    for line in open(trace):
        n, v = line.split()
        lvl = int(v, 16) >> bit & 1
        if lvl != last:
            pts.append((int(n), lvl))
            last = lvl
    return pts


def main(msgs_path, trace_path):
    msgs = [it["msg"] for it in json.load(open(msgs_path))]
    pts = runs(trace_path)
    errs = []
    if pts[0][1] != 0:
        errs.append("line does not start low")
    # list of (start, level, length) for complete runs; final run open
    rr = [(pts[i][0], pts[i][1], pts[i + 1][0] - pts[i][0]) for i in range(len(pts) - 1)]
    # frames: a mark following a space longer than 5t (or the initial idle)
    frames, cur = [], None
    for k, (s, lvl, ln) in enumerate(rr):
        if lvl == 1:
            if cur is None:
                cur = [s, []]
            cur[1].append((1, ln))
        else:
            if cur is not None:
                if ln > 5 * T:
                    frames.append((cur[0], cur[1], s, ln))
                    cur = None
                else:
                    cur[1].append((0, ln))
    if cur is not None:
        # the last frame: trailing space is the open final run
        frames.append((cur[0], cur[1], pts[-1][0], None))
    if pts[-1][1] != 0:
        errs.append("line does not end low")
    print(f"{len(frames)} frames, {len(msgs)} messages")
    if len(frames) != len(msgs):
        errs.append(f"frame count {len(frames)} != message count {len(msgs)}")
    worst = 0.0
    starts = []
    for fi, (start, segs, end, after) in enumerate(frames):
        starts.append(start)
        halves = []
        for lvl, ln in segs:
            n = round(ln / T)
            e = ln / (n * T) - 1 if n else 9
            worst = max(worst, abs(e))
            if n == 0 or abs(e) > TOL:
                errs.append(f"frame {fi}: run of {ln} clocks ({ln / T:.3f} t) off a whole t")
            halves += [lvl] * n
        dur = end - start
        nhalf = len(halves)
        halves += [0] * (52 - nhalf)            # a final '1' bit ends in a space
        if len(halves) != 52:
            errs.append(f"frame {fi}: {len(halves)} t long, expected 52")
            continue
        if halves[:8] != [1] * 6 + [0] * 2:
            errs.append(f"frame {fi}: bad leader")
        def bit(h0, h1):
            if (h0, h1) == (1, 0):
                return 1
            if (h0, h1) == (0, 1):
                return 0
            return None
        bits = [bit(halves[8 + 2 * i], halves[9 + 2 * i]) for i in range(4)]
        tr = halves[16:20]
        tog = 1 if tr == [1, 1, 0, 0] else 0 if tr == [0, 0, 1, 1] else None
        data = [bit(halves[20 + 2 * i], halves[21 + 2 * i]) for i in range(16)]
        if None in bits or None in data or tog is None:
            errs.append(f"frame {fi}: bi-phase violation {halves}")
            continue
        if bits != [1, 0, 0, 0]:
            errs.append(f"frame {fi}: start/mode bits {bits}")
        a = int("".join(map(str, data[:8])), 2)
        c = int("".join(map(str, data[8:])), 2)
        got = {"address": a, "command": c, "toggle": tog}
        # frame end = end of the last bit = start + 52 t (from the last mark edge)
        fend = start + sum(ln for _, ln in segs) + (52 - nhalf) * T
        print(f"frame {fi} @{start}: {got}  ({(fend - start) / T:.3f} t)")
        if fi < len(msgs) and got != {k: int(msgs[fi][k]) for k in got}:
            errs.append(f"frame {fi}: got {got}, expected {msgs[fi]}")
        if fi + 1 < len(frames):
            free = frames[fi + 1][0] - fend
            if free < 6 * T * (1 - TOL):
                errs.append(f"frame {fi}: signal-free {free / T:.2f} t < 6 t -10%")
            rep = frames[fi + 1][0] - start
            print(f"   free {free / T:.2f} t, repetition {rep / T:.3f} t ({rep / CLK * 1e3:.3f} ms)")
            if rep < 240 * T * (1 - TOL):
                errs.append(f"frame {fi}: repetition {rep / T:.2f} t < 240 t -10%")
    print(f"worst run error {worst * 100:.4f} %")
    for e in errs:
        print("ERROR:", e)
    print("OK" if not errs else f"{len(errs)} problems")
    return 0 if not errs else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
