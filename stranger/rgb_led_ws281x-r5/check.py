"""My own WS2812B checker, written from TASK.md (not the judge).

    python3 stranger/rgb_led_ws281x/check.py MSGS.json TRACE.txt

Decodes DIN (pin 8, bit 8 of the trace value) into frames split by RESET
(low >= 2501 clocks) and checks every TASK.md limit: low from clock 0, T0H/T0L,
T1H/T1L windows, no in-frame low > 50 clocks, 24 x n bits per frame, G R B MSB
first, last frame followed by its RESET, and other pins never move.
"""
import json
import sys


def main(msgs_path, trace_path, end_clock=None):
    msgs = [it["msg"] for it in json.load(open(msgs_path))]
    ch = []
    for line in open(trace_path):
        n, v = line.split()
        ch.append((int(n), int(v, 16)))
    errs = []
    # pins 0-7 are released (the bench shows them pulled up): they only must not move
    if len({v & ~(1 << 8) for _, v in ch}) != 1 or any(v & 0x7E00 for _, v in ch):
        errs.append("a pin other than 8 moved")
    if ch[0][1] >> 8 & 1:
        errs.append("DIN high at clock 0")
    # runs of DIN level
    edges = []
    last = None
    for n, v in ch:
        b = v >> 8 & 1
        if b != last:
            edges.append((n, b))
            last = b
    end = end_clock if end_clock is not None else edges[-1][0] + 1
    runs = []  # (level, start, length)
    for i, (n, b) in enumerate(edges):
        nxt = edges[i + 1][0] if i + 1 < len(edges) else end
        runs.append((b, n, nxt - n))
    frames, cur = [], []
    hist = {}
    i = 0
    # skip leading low
    if runs and runs[0][0] == 0:
        i = 1
    while i < len(runs):
        lvl, st, ln = runs[i]
        assert lvl == 1
        low = runs[i + 1][2] if i + 1 < len(runs) else None
        last_in_frame = low is None or low >= 2501
        if 250 // 20 <= ln <= 550 // 20 and (ln * 20 >= 250 and ln * 20 <= 550):
            bit = 0
        elif 650 <= ln * 20 <= 950:
            bit = 1
        else:
            errs.append(f"clock {st}: high of {ln} clocks fits neither code")
            bit = None
        if not last_in_frame:
            lo, hi = ((700, 1000) if bit == 0 else (300, 600))
            if not lo <= low * 20 <= hi:
                errs.append(f"clock {st}: bit {bit} low {low} clocks out of {lo}..{hi} ns")
            if low > 50:
                errs.append(f"clock {st}: in-frame low {low} clocks > 1 us")
        hist[(bit, ln, None if last_in_frame else low)] = hist.get((bit, ln, None if last_in_frame else low), 0) + 1
        cur.append(bit)
        if last_in_frame:
            if low is None:
                errs.append("last frame not followed by RESET (trace ends high)")
            elif low < 2501:
                errs.append(f"RESET after clock {st} only {low} clocks")
            frames.append(cur)
            cur = []
        i += 2
    if len(frames) != len(msgs):
        errs.append(f"{len(frames)} frames, {len(msgs)} messages")
    for k, (f, m) in enumerate(zip(frames, msgs)):
        want = []
        for r, g, b in m:
            for byte in (g, r, b):
                want += [(byte >> (7 - j)) & 1 for j in range(8)]
        if f != want:
            errs.append(f"frame {k}: {len(f)} bits, want {len(want)}; mismatch")
    print("bit shapes (bit, high clocks, low clocks):", sorted(hist.items(), key=str))
    print(f"{len(frames)} frames decoded, {sum(map(len, frames))} bits")
    print("ERRORS:\n  " + "\n  ".join(errs[:20]) if errs else "CHECK OK")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else None))
