"""Independent PWB checker, written from TASK.md: decode a run_handin trace of
DATA (pin 8 = bit 8 of the trace value) and check every TASK.md limit.

    python3 stranger/r5pwb/check.py MSGS.json TRACE.txt [tail_clocks]
"""
import json
import sys

US = 50  # clocks per us


def main():
    msgs = [it["msg"] for it in json.load(open(sys.argv[1]))]
    tail = int(sys.argv[3]) if len(sys.argv) > 3 else 1000
    ch = [tuple(int(t, 16) if i else int(t) for i, t in enumerate(l.split())) for l in open(sys.argv[2])]
    # DATA level changes
    edges, lvl = [], None
    for n, v in ch:
        b = (v >> 8) & 1
        if b != lvl:
            edges.append((n, b))
            lvl = b
    end = ch[-1][0]  # last change clock; recording length unknown here: use the tail
    errs = []
    if edges[0] != (0, 0):
        errs.append("DATA not low at clock 0")
    if edges[-1][1] != 0:
        errs.append("DATA high at end")
    pulses = []  # (rise, fall)
    for i in range(1, len(edges), 2):
        pulses.append((edges[i][0], edges[i + 1][0] if i + 1 < len(edges) else None))
    frames, cur, prev_fall = [], None, None
    for r, f in pulses:
        w = (f - r) / US
        low = None if prev_fall is None else (r - prev_fall) / US
        if prev_fall is None or low >= 150:
            if cur is not None:
                frames.append(cur)
            if not 35 <= w <= 45:
                errs.append(f"start pulse at {r}: {w} us")
            cur = []
        else:
            if not 8 <= low <= 12:
                errs.append(f"low before pulse at {r}: {low} us")
            if 8 <= w <= 12:
                cur.append(0)
            elif 18 <= w <= 22:
                cur.append(1)
            else:
                errs.append(f"pulse at {r}: {w} us")
        prev_fall = f
    if cur is not None:
        frames.append(cur)
    got = []
    for bits in frames:
        if len(bits) % 8:
            errs.append(f"frame of {len(bits)} bits")
        got.append([int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits) - len(bits) % 8, 8)])
    if got != msgs:
        errs.append(f"decoded {got} != sent {msgs}")
    print(f"{len(frames)} frames, {len(pulses)} pulses, last fall at {prev_fall}, last change {end}")
    widths = sorted({(f - r) for r, f in pulses})
    print("pulse widths (clocks):", widths)
    lows = sorted({(pulses[i + 1][0] - pulses[i][1]) for i in range(len(pulses) - 1)})
    print("low gaps (clocks):", lows[:4], "...", lows[-3:])
    print("OK" if not errs else "FAIL:\n  " + "\n  ".join(errs[:20]))


if __name__ == "__main__":
    main()
