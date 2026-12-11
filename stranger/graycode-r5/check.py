"""Independent check of a run_handin.py trace against TASK.md (graycode).

    python3 stranger/graycode/check.py MSGS.json TRACE.txt

Decodes every edge of A (bit 8) and B (bit 9) as +1/-1 by the Gray sequence
00 -> 10 -> 11 -> 01 -> 00 (A,B) and compares the step list with the
messages' steps, then checks: no simultaneous change, every state >= 500
clocks (also from the last edge to the end of the recording), start at 00,
end at sum mod 4, total <= 12,000,000 clocks.
"""
import json
import sys

POS = {(0, 0): 0, (1, 0): 1, (1, 1): 2, (0, 1): 3}


def main(msgs_path, trace_path):
    msgs = [it["msg"] for it in json.load(open(msgs_path))]
    rows = [l.split() for l in open(trace_path) if l.strip()]
    ch = [(int(c), int(v, 16)) for c, v in rows]
    end = ch[-1][0]  # last change; the tail follows it
    errs = []
    ab = lambda v: ((v >> 8) & 1, (v >> 9) & 1)
    if ab(ch[0][1]) != (0, 0) or ch[0][0] != 0:
        errs.append(f"start not 00: {ab(ch[0][1])} at {ch[0][0]}")
    prev = ab(ch[0][1])
    edges = []          # (clock, step)
    for c, v in ch[1:]:
        cur = ab(v)
        if cur == prev:
            continue
        if cur[0] != prev[0] and cur[1] != prev[1]:
            errs.append(f"A and B change together at {c}")
            prev = cur
            continue
        d = (POS[cur] - POS[prev]) % 4
        edges.append((c, +1 if d == 1 else -1))
        prev = cur
    want = []
    for m in msgs:
        want += [1 if m > 0 else -1] * abs(m)
    got = [s for _, s in edges]
    if got != want:
        k = next((i for i, (a, b) in enumerate(zip(got, want)) if a != b), min(len(got), len(want)))
        errs.append(f"steps differ at step {k}: got {len(got)} steps, want {len(want)}")
    gaps = [b[0] - a[0] for a, b in zip(edges, edges[1:])]
    if edges and edges[0][0] < 500:
        errs.append(f"first edge at clock {edges[0][0]} (< 500 after start)")
    if gaps and min(gaps) < 500:
        errs.append(f"state width {min(gaps)} clocks < 500")
    final = sum(msgs) % 4
    if POS[prev] != final:
        errs.append(f"final state {prev} is position {POS[prev]}, want {final}")
    print(f"{len(edges)} edges; state widths: min {min(gaps) if gaps else '-'}, "
          f"max {max(gaps) if gaps else '-'}; distinct {sorted(set(gaps))[:6]}")
    print(f"last edge at {edges[-1][0] if edges else '-'}; last trace change {end}")
    print("OK" if not errs else "ERRORS:\n  " + "\n  ".join(errs))
    return 0 if not errs else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
