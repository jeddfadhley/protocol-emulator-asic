"""Independent S/PDIF checker for a run_handin.py trace (written from TASK.md).

    python3 stranger/spdif/check_spdif.py MSGS.json TRACE.txt

Decodes pin 8 (bit 8 of the trace value) as biphase-mark with preambles,
then checks every rule of TASK.md "What must be on the wire" and the timing
limits, and compares the decoded frames with the messages.
"""
import json
import sys

UI = 3125 / 384
PRE = {"Z": "11101000", "X": "11100010", "Y": "11100100"}
CS_ONES = {2, 25, 32, 33, 35}


def load_trace(path, bit=8):
    edges, last, first = [], None, True
    other = []
    for line in open(path):
        n, v = line.split()
        n, v = int(n), int(v, 16)
        lvl = v >> bit & 1
        if last is None:
            last = lvl
            init = lvl
            continue
        if lvl != last:
            edges.append(n)
            last = lvl
        else:
            other.append(n)
    return init, edges, other


def main(msgs_path, trace_path):
    items = json.load(open(msgs_path))
    msgs = [it["msg"] for it in items]
    exp = []
    for m in msgs:
        for f in m["frames"]:
            exp.append((f[0], f[1], m["validity"]))
    init, edges, other = load_trace(trace_path)
    errs = []
    if other:
        errs.append(f"other pins changed at clocks {other[:5]}")
    # stream start: at most one level change before it, and >= 1042 clocks still before it
    # the stream's first edge: the first edge followed by a ~3 UI pulse
    k0 = None
    for k in range(len(edges) - 1):
        if abs((edges[k + 1] - edges[k]) / UI - 3) < 0.3:
            k0 = k
            break
    if k0 is None:
        print("no preamble found")
        return 1
    if k0 > 1:
        errs.append(f"{k0} level changes before the stream")
    if edges[k0] - (edges[k0 - 1] if k0 else 0) < 1042:
        errs.append("line not still for 1042 clocks before the stream")
    E = edges[k0:]
    # pulse lengths in UI
    units = []
    for a, b in zip(E, E[1:]):
        u = (b - a) / UI
        r = round(u)
        if r not in (1, 2, 3) or abs(u - r) > 0.25:
            errs.append(f"pulse of {b - a} clocks ({u:.2f} UI) at clock {a}")
        units.append(r)
    # UI index of every edge
    idx = [0]
    for r in units:
        idx.append(idx[-1] + r)
    total_ui = idx[-1]
    # level per UI: level after edge 0 is ~level before
    lvl0 = 1 - (init if k0 == 0 else (init ^ (k0 % 2)))
    levels = []
    lv = lvl0
    for r in units:
        levels += [lv] * r
        lv ^= 1
    # after the last edge: line steady (the last edge starts a slot after P)
    nsub = total_ui // 64
    if total_ui % 64 != 0:
        errs.append(f"stream is {total_ui} UI, not whole subframes (+{total_ui % 64})")
    # the last edge must be at a subframe boundary (start of next preamble slot)
    frames = []
    for s in range(nsub):
        seg = levels[64 * s:64 * s + 64]
        before = levels[64 * s - 1] if s else 1 - lvl0
        pat = "".join(str(x ^ before) for x in seg[:8])
        kind = [k for k, p in PRE.items() if p == pat]
        if not kind:
            errs.append(f"subframe {s}: bad preamble {pat}")
            kind = ["?"]
        bits = []
        prev = seg[7]
        for t in range(4, 32):
            a, b = seg[2 * t], seg[2 * t + 1]
            if a == prev:
                errs.append(f"subframe {s} slot {t}: no transition at slot start")
            bits.append(int(a != b))
            prev = b
        if sum(bits) % 2:
            errs.append(f"subframe {s}: parity odd")
        audio = sum(b << i for i, b in enumerate(bits[:24]))
        frames.append((kind[0], audio, bits[24], bits[25], bits[26]))
    if nsub % 2:
        errs.append("odd number of subframes")
    nf = nsub // 2
    if nf != len(exp):
        errs.append(f"{nf} frames on the wire, {len(exp)} expected")
    for f in range(min(nf, len(exp))):
        s1, s2 = frames[2 * f], frames[2 * f + 1]
        want1 = "Z" if f % 192 == 0 else "X"
        if s1[0] != want1 or s2[0] != "Y":
            errs.append(f"frame {f}: preambles {s1[0]}{s2[0]}")
        L, R, V = exp[f]
        if (s1[1], s2[1]) != (L, R):
            errs.append(f"frame {f}: audio {s1[1]:06x} {s2[1]:06x}, expected {L:06x} {R:06x}")
        c = int(f % 192 in CS_ONES)
        for s in (s1, s2):
            if s[2] != V:
                errs.append(f"frame {f}: V={s[2]} expected {V}")
            if s[3] != 0:
                errs.append(f"frame {f}: U=1")
            if s[4] != c:
                errs.append(f"frame {f}: C={s[4]} expected {c}")
    # rate
    avg = (E[-1] - E[0]) / total_ui
    ppm = (avg / UI - 1) * 1e6
    if abs(ppm) > 1000:
        errs.append(f"rate {ppm:.0f} ppm")
    # jitter: least-squares grid per 8192-UI window, step 512 UI
    worst = 0.0
    starts = list(range(0, max(1, total_ui - 8192) + 1, 512)) + [max(0, total_ui - 8192)]
    j = 0
    for st in starts:
        pts = [(i, t) for i, t in zip(idx, E) if st <= i < st + 8192]
        n = len(pts)
        mi = sum(p[0] for p in pts) / n
        mt = sum(p[1] for p in pts) / n
        sxx = sum((p[0] - mi) ** 2 for p in pts)
        sxy = sum((p[0] - mi) * (p[1] - mt) for p in pts)
        b = sxy / sxx
        a = mt - b * mi
        w = max(abs(t - (a + b * i)) for i, t in pts)
        worst = max(worst, w)
    if worst > 0.91:
        errs.append(f"jitter {worst:.3f} clocks")
    print(f"{nf} frames, {total_ui} UI, avg UI {avg:.5f} clk ({ppm:+.1f} ppm), "
          f"worst grid deviation {worst:.3f} clk, last edge at clock {E[-1]}, "
          f"idle before stream {edges[k0] - (edges[k0 - 1] if k0 else 0)} clk")
    for e in errs[:30]:
        print("ERROR", e)
    print("OK" if not errs else f"{len(errs)} errors")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
