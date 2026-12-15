"""Strict ORDINAL-4 decoder written from TASK.md, plus a nominal-timing report.

    python3 check.py MSGS.json TRACE.txt SETUP_END

TRACE is run_tx.py's --trace output ("<clock> <hex>" per change). The
capture starts at SETUP_END (the clock setup() returned) and runs to the
end of the run (last trace line is not the end: pass --end N, default the
runner's total clocks are unknown so we use last change + 100,000).
"""
import itertools
import json
import sys

PERMS = {p: i for i, p in enumerate(itertools.permutations(range(4)))}


def decode(changes, start, n_end):
    """changes: [(clock, value)], value bits 0..3 are the wires.
    Returns (messages, errors, spacings)."""
    errs = []
    # level at capture start
    lvl = None
    for c, v in changes:
        if c <= start:
            lvl = v & 15
    if lvl != 15:
        errs.append(f"E1 first sample {lvl}")
    edges = []          # (index, toggled-wire)
    for c, v in changes:
        if c <= start:
            continue
        nv = v & 15
        if nv == lvl:
            continue
        d = nv ^ lvl
        if bin(d).count("1") != 1:
            errs.append(f"E2 at {c - start}: {lvl:04b}->{nv:04b}")
            lvl = nv
            continue
        edges.append((c - start, d.bit_length() - 1))
        lvl = nv
    N = n_end - start
    if edges and N - edges[-1][0] < 400:
        errs.append("E4 cut off")
    # segment
    msgs_edges, cur = [], []
    for e in edges:
        if cur and e[0] - cur[-1][0] >= 400:
            msgs_edges.append(cur)
            cur = []
        cur.append(e)
    if cur:
        msgs_edges.append(cur)
    out, spac, gaps = [], [], []
    for k in range(1, len(msgs_edges)):
        gaps.append(msgs_edges[k][0][0] - msgs_edges[k - 1][-1][0])
    for me in msgs_edges:
        bad = None
        for j in range(1, len(me)):
            d = me[j][0] - me[j - 1][0]
            spac.append((j % 4, d))
            ok = (32 <= d <= 48) if j % 4 else (80 <= d <= 120)
            if not ok and bad is None:
                bad = f"E3 edge {j} spacing {d}"
        if bad is None and len(me) % 4:
            bad = "E5"
        vals = []
        if bad is None:
            for g in range(len(me) // 4):
                order = tuple(w for _, w in me[4 * g:4 * g + 4])
                if sorted(order) != [0, 1, 2, 3]:
                    bad = "E6"
                    break
                vals.append(PERMS[order])
        if bad is None:
            ng = len(vals)
            if ng % 2 or not 6 <= ng <= 36:
                bad = f"E7 {ng} groups"
        if bad is None:
            if vals[0] != 23 or vals[-1] != 18 or any(not 0 <= v <= 15 for v in vals[1:-1]):
                bad = f"E8 {vals}"
        if bad is None:
            nib = vals[1:-1]
            by = [nib[i] * 16 + nib[i + 1] for i in range(0, len(nib), 2)]
            chk = (7 + sum((i + 1) * b for i, b in enumerate(by[:-1]))) % 251
            if chk != by[-1]:
                bad = f"E9 {by}"
            else:
                out.append({"tag": by[0], "data": by[1:-1]})
        if bad:
            errs.append(bad)
    return out, errs, spac, gaps


def main():
    msgs = [it["msg"] for it in json.load(open(sys.argv[1]))]
    changes = [(int(a), int(b, 16)) for a, b in (l.split() for l in open(sys.argv[2]))]
    start = int(sys.argv[3])
    n_end = int(sys.argv[4])
    got, errs, spac, gaps = decode(changes, start, n_end)
    intra = sorted({d for m, d in spac if m})
    inter = sorted({d for m, d in spac if not m})
    print("intra-group spacings seen:", intra, " inter-group:", inter)
    print("message gaps (samples):", min(gaps) if gaps else None, max(gaps) if gaps else None)
    norm = [{"tag": m["tag"], "data": list(m.get("data", []))} for m in msgs]
    print("errors:", errs)
    print("decoded == sent:", got == norm, f"({len(got)} of {len(norm)})")
    ok = not errs and got == norm and intra == [40] and inter == [100]
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
