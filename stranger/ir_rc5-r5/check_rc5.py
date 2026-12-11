"""Independent RC-5 checker for a run_handin.py trace (written from TASK.md).

    python3 check_rc5.py TRACE MSGS.json TOTAL_CLOCKS [TAIL]

Decodes pin 8 (bit 8 of the trace value) as demodulated, active-low RC-5
and checks every bit and every timing limit in TASK.md.
"""
import json
import sys

CLK = 50e6
HALF = 888.9e-6
FULL = 1777.8e-6
TOL = 0.05


def main():
    trace, msgs_file, total = sys.argv[1], sys.argv[2], int(sys.argv[3])
    tail = int(sys.argv[4]) if len(sys.argv) > 4 else 1000
    msgs = [it["msg"] for it in json.load(open(msgs_file))]
    edges, last = [], None          # (clock, new level)
    for line in open(trace):
        n, v = line.split()
        lvl = int(v, 16) >> 8 & 1
        if lvl != last:
            if last is not None:
                edges.append((int(n), lvl))
            elif lvl == 1:
                edges.append((int(n), 1))
            last = lvl
    errs = []
    if not edges or edges[0][1] != 1:
        sys.exit("pin never goes high")
    t_high = edges[0][0]
    rest = edges[1:]
    # split into frames: a gap of more than 2 bit times ends a frame
    frames, cur = [], []
    for e in rest:
        if cur and (e[0] - cur[-1][0]) / CLK > 2 * FULL * (1 + TOL):
            frames.append(cur)
            cur = []
        cur.append(e)
    if cur:
        frames.append(cur)
    if len(frames) != len(msgs):
        errs.append(f"{len(frames)} frames, expected {len(msgs)}")
    s1_mids = []
    for k, (fr, m) in enumerate(zip(frames, msgs)):
        if fr[0][1] != 0:
            errs.append(f"frame {k}: first edge is not falling")
            continue
        for a, b in zip(fr, fr[1:]):
            d = (b[0] - a[0]) / CLK
            if not (abs(d - HALF) <= HALF * TOL or abs(d - FULL) <= FULL * TOL):
                errs.append(f"frame {k}: edge interval {d * 1e6:.1f} us")
        # Manchester decode: mid-bit edges
        bits, i = [], 0
        bits.append(1 if fr[0][1] == 0 else 0)
        while True:
            t = fr[i][0]
            if i + 1 >= len(fr):
                break
            d = (fr[i + 1][0] - t) / CLK
            if abs(d - FULL) <= FULL * TOL:
                i += 1
            elif abs(d - HALF) <= HALF * TOL:
                if i + 2 >= len(fr):
                    break           # boundary edge returning the line to idle
                i += 2
            else:
                errs.append(f"frame {k}: bad interval")
                break
            bits.append(1 if fr[i][1] == 0 else 0)
        # an idle-return edge must come only after a final 1 bit
        if fr[-1][1] != 1:
            errs.append(f"frame {k}: line not left high")
        s1_mids.append(fr[0][0])
        c = m["command"]
        want = [1, 1 - (c >> 6 & 1), m["toggle"]] + \
               [m["address"] >> b & 1 for b in range(4, -1, -1)] + \
               [c >> b & 1 for b in range(5, -1, -1)]
        if bits != want:
            errs.append(f"frame {k}: bits {bits} want {want}")
        dur = (fr[-1][0] - fr[0][0]) / CLK
        print(f"frame {k}: {''.join(map(str, bits))} {m} "
              f"S1 mid at {fr[0][0] / CLK * 1e3:.3f} ms, span {dur * 1e3:.3f} ms")
    if s1_mids:
        lead = (s1_mids[0] - t_high) / CLK - HALF
        print(f"idle before first S1: {lead * 1e3:.3f} ms (min 84.44)")
        if lead < 84.44e-3:
            errs.append("idle before first frame too short")
    for a, b in zip(s1_mids, s1_mids[1:]):
        d = (b - a) / CLK
        print(f"S1-to-S1: {d * 1e3:.3f} ms (min 108.09)")
        if d < 108.09e-3:
            errs.append(f"frames too close: {d * 1e3:.3f} ms")
    fin = total - tail
    lastedge = rest[-1][0] if rest else t_high
    print(f"last edge {lastedge}, finish returned at {fin} "
          f"({(lastedge - fin) / CLK * 1e3:+.3f} ms, must be <= +5)")
    if (lastedge - fin) / CLK > 5e-3:
        errs.append("last edge more than 5 ms after finish")
    print("OK" if not errs else "ERRORS:\n  " + "\n  ".join(errs))
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
