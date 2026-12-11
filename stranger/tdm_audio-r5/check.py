"""Independent check of a run_handin.py trace against TASK.md (tdm_audio).

    python3 stranger/tdm_audio/check.py MSGS.json TRACE.txt

Pins: BCLK bit 8, FS bit 9, DATA bit 10 of the trace value. 20 ns per clock.
"""
import json
import sys

CLK_NS = 20.0
BCLK, FS, DAT = 8, 9, 10


def main(msgs_path, trace_path):
    msgs = [it["msg"] for it in json.load(open(msgs_path))]
    ch = [tuple(int(x, 16) if i else int(x) for i, x in enumerate(l.split())) for l in open(trace_path)]
    n = ch[-1][0] + 1
    vals = [0] * n
    k = 0
    cur = 0
    for t in range(n):
        while k < len(ch) and ch[k][0] == t:
            cur = ch[k][1]
            k += 1
        vals[t] = cur
    bit = lambda t, p: (vals[t] >> p) & 1
    errs = []
    # idle before first activity: all three lines low
    first = next(t for t in range(n) if vals[t] & 0x700)
    if any(vals[t] & 0x700 for t in range(first)):
        errs.append("lines not low before first message")
    rises = [t for t in range(1, n) if bit(t, BCLK) and not bit(t - 1, BCLK)]
    falls = [t for t in range(1, n) if not bit(t, BCLK) and bit(t - 1, BCLK)]
    # other pins never change outside 8..10
    for t in range(1, n):
        if (vals[t] ^ vals[t - 1]) & ~0x700 & 0xFFFF:
            errs.append(f"unexpected pin change at {t}")
            break
    # data / FS changes: strictly after a rising edge, within 0.8 T of it
    T = 4 * CLK_NS
    rise_set = set(rises)
    import bisect
    for p in (FS, DAT):
        for t in range(1, n):
            if bit(t, p) != bit(t - 1, p):
                if t in rise_set:
                    errs.append(f"pin {p} changes on a rising edge at {t}")
                i = bisect.bisect_left(rises, t) - 1
                if i >= 0 and i + 1 < len(rises) and rises[i + 1] - rises[i] <= 5:
                    # inside a running clock: must be within 0.8 T after the previous rise
                    if (t - rises[i]) * CLK_NS > 0.8 * T:
                        errs.append(f"pin {p} change at {t} is {(t - rises[i]) * CLK_NS} ns after rise")
    # split into bursts (pauses = gap > 1.5 T)
    bursts, curb = [], [rises[0]]
    for a, b in zip(rises, rises[1:]):
        if (b - a) * CLK_NS > 1.5 * T:
            bursts.append(curb)
            curb = [b]
        else:
            per = (b - a) * CLK_NS
            if not 73.2 <= per <= 89.5:
                errs.append(f"period {per} ns at {b}")
            curb.append(b)
    bursts.append(curb)
    # high/low times inside bursts
    for r in rises:
        j = bisect.bisect_right(falls, r)
        if j < len(falls):
            hi = falls[j] - r
            if hi * CLK_NS < 0.35 * T:
                errs.append(f"high time {hi} clk at {r}")
    for f in falls:
        j = bisect.bisect_right(rises, f)
        if j < len(rises) and rises[j] - f < 10:
            if (rises[j] - f) * CLK_NS < 0.35 * T:
                errs.append(f"low time at {f}")
    # FS must be low during pauses (between bursts)
    for b1, b2 in zip(bursts, bursts[1:]):
        if any(bit(t, FS) for t in range(b1[-1] + 3, b2[0] - 6)):
            errs.append(f"FS high during pause {b1[-1]}..{b2[0]}")
    # decode: sample FS and DATA at each rising edge (value in the clock before the edge)
    frames, nframes_per_burst = [], []
    for b in bursts:
        fs = [bit(r - 1, FS) for r in b]
        d = [bit(r - 1, DAT) for r in b]
        starts = [i + 1 for i, v in enumerate(fs) if v]
        cnt = 0
        for s, s2 in zip(starts, starts[1:]):
            if s2 - s != 256:
                errs.append(f"FS spacing {s2 - s} in burst at {b[0]}")
        for s in starts:
            if s + 256 > len(b):
                errs.append(f"incomplete frame at edge {s} of burst at {b[0]} ({len(b) - s} bits)")
                continue
            bits = d[s:s + 256]
            w = []
            for k in range(16):
                v = int("".join(map(str, bits[16 * k:16 * k + 16])), 2)
                w.append(v - 65536 if v & 0x8000 else v)
            frames.append(w)
            cnt += 1
        # every edge of a burst must belong to a frame, except the lead-in FS edge
        if starts:
            extra = len(b) - (starts[-1] + 256) + (starts[0] - 1)
            if extra:
                errs.append(f"burst at {b[0]}: {extra} edges outside frames")
        nframes_per_burst.append(cnt)
    exp = [f for m in msgs for f in m]
    if frames != exp:
        errs.append(f"frames differ: got {len(frames)}, expected {len(exp)}")
        for i, (a, b) in enumerate(zip(frames, exp)):
            if a != b:
                errs.append(f"first diff frame {i}: {a} vs {b}")
                break
    # a burst must contain whole messages (pauses only between messages)
    bounds = set()
    acc = 0
    for m in msgs:
        acc += len(m)
        bounds.add(acc)
    acc = 0
    for c in nframes_per_burst:
        acc += c
        if acc not in bounds:
            errs.append(f"pause inside a message after frame {acc}")
    print(f"{len(rises)} rising edges, {len(bursts)} bursts {nframes_per_burst}, {len(frames)} frames decoded")
    print("OK" if not errs else "ERRORS:\n  " + "\n  ".join(errs[:20]))
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
