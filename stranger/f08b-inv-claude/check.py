"""Strict SWL-4 decoder written from TASK.md's receiver algorithm, plus nominal
timing report. Usage:
    python3 stranger/f08b/check.py MSGS.json TRACE.txt SETUP_END
TRACE is run_tx.py's --trace; the capture is [SETUP_END, last line clock + tail]
(run_tx prints the total clock count; pass it as 4th arg)."""
import json
import sys


def load(trace, start, end):
    ch = []
    for line in open(trace):
        n, v = line.split()
        ch.append((int(n), int(v, 16) & 0xF))
    # sample value at clock start
    v0 = 0
    for n, v in ch:
        if n <= start:
            v0 = v
    samples = [v0]
    events = [(n - start, v) for n, v in ch if start < n < end]
    return v0, events, end - start


def decode(v0, events, length):
    errs, msgs = [], []
    if v0 != 0:
        errs.append("first sample not 0")
    # edges per wire
    rises, falls, dedges = [], [], []
    prev = v0
    for i, v in events:
        d = prev ^ v
        if d & 1:
            (rises if v & 1 else falls).append(i)
        if d & 0xE:
            dedges.append(i)
        prev = v
    last = prev
    if last != 0:
        errs.append("last sample not 0")
    # sample value lookup
    def at(i):
        val = v0
        for n, v in events:
            if n <= i:
                val = v
            else:
                break
        return val
    pulses = []
    for r in rises:
        f = next((x for x in falls if x > r), None)
        if f is None:
            errs.append(f"pulse at {r} cut off")
            continue
        pulses.append((r, f))
    cur, msgsp = [], []
    widths, lows = [], []
    for k, (r, f) in enumerate(pulses):
        w = f - r
        widths.append(w)
        if 33 <= w <= 47:
            b3 = 0
        elif 71 <= w <= 89:
            b3 = 1
        else:
            errs.append(f"bad width {w} at {r}")
            b3 = 0
        for e in dedges:
            if r - 12 <= e <= f + 12:
                errs.append(f"data edge {e} in keep-out of pulse {r}-{f}")
        n = b3 << 3 | (at(r) >> 1) & 7
        cur.append(n)
        if k + 1 < len(pulses):
            L = pulses[k + 1][0] - f
            lows.append(L)
            if 52 <= L <= 68:
                continue
            if L < 250:
                errs.append(f"timing error low {L} at {f}")
        else:
            if length - f < 250:
                errs.append("message cut off at end")
        msgsp.append(cur)
        cur = []
    for nib in msgsp:
        if len(nib) % 2 or not 4 <= len(nib) <= 34:
            errs.append(f"pulse count {len(nib)}")
            continue
        by = [16 * nib[2 * i] + nib[2 * i + 1] for i in range(len(nib) // 2)]
        data, chk = by[:-1], by[-1]
        c = 0xA5
        for b in data:
            c = ((c << 1) | (c >> 7)) & 0xFF
            c ^= b
        if c != chk:
            errs.append(f"check mismatch {data} {chk:#x} != {c:#x}")
        msgs.append(data)
    return msgs, errs, sorted(set(widths)), sorted(set(lows))


def main():
    msgs = [it["msg"] for it in json.load(open(sys.argv[1]))]
    start, end = int(sys.argv[3]), int(sys.argv[4])
    v0, ev, length = load(sys.argv[2], start, end)
    got, errs, ws, ls = decode(v0, ev, length)
    print("widths", ws, "low times", ls[:20], "..." if len(ls) > 20 else "")
    print("errors:", errs[:10])
    print("decoded == sent:", got == msgs, f"({len(got)} messages)")
    return 0 if got == msgs and not errs else 1


if __name__ == "__main__":
    sys.exit(main())
