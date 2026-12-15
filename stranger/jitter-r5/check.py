"""Independent check of a run_handin.py trace against TASK.md (jitter).

    python3 check.py MSGS.json TRACE.txt

Rebuilds every edge of CLK (bit 8) and SIG (bit 9) and checks, exactly:
cycle i of message m: CLK rises at r, falls at r + P/2, next rise of the
burst at r + P; SIG rises at r + d_i and falls at r + P/2 + d_i; between
bursts both low and the next burst's first rise >= last rise + P; low on
the first and the last recorded clock; no other output bit ever changes.
"""
import json
import sys


def edges(changes, bit):
    out, last = [], None
    for t, v in changes:
        b = (v >> bit) & 1
        if last is not None and b != last:
            out.append((t, b))
        last = b
    return out


def main():
    msgs = [it["msg"] for it in json.load(open(sys.argv[1]))]
    ch = [(int(a), int(b, 16)) for a, b in (l.split() for l in open(sys.argv[2]) if l.strip())]
    errs = []
    v0 = ch[0][1]
    if v0 & 0x300:
        errs.append("CLK/SIG not low at clock 0")
    if ch[-1][1] & 0x300:
        errs.append("CLK/SIG not low at the end")
    others = {v & 0xFFFF & ~0x300 for _, v in ch}
    if len(others) > 1:
        errs.append(f"other output bits change: {sorted(hex(o) for o in others)}")
    ce, se = edges(ch, 8), edges(ch, 9)
    exp_c, exp_s = [], []
    t = None
    prev_rise, prev_p = None, None
    ci = 0
    for m in msgs:
        P, ds = m["period"], m["delays"]
        H = P // 2
        for i, d in enumerate(ds):
            if ci + 1 >= len(ce):
                errs.append("missing CLK edges")
                break
            r, rb = ce[ci]
            f, fb = ce[ci + 1]
            if rb != 1 or fb != 0:
                errs.append(f"CLK edge order wrong at {r}")
            if f - r != H:
                errs.append(f"CLK high {f - r} != {H} at {r}")
            if prev_rise is not None:
                gap = r - prev_rise
                if i > 0 and gap != P:
                    errs.append(f"period {gap} != {P} at {r}")
                if i == 0 and gap < prev_p:
                    errs.append(f"burst gap {gap} < {prev_p} at {r}")
            exp_s += [(r + d, 1), (f + d, 0)]
            prev_rise, prev_p = r, P
            ci += 2
    if ci != len(ce):
        errs.append(f"{len(ce)} CLK edges, expected {ci}")
    if se != exp_s:
        bad = next((k for k, (a, b) in enumerate(zip(se, exp_s)) if a != b), min(len(se), len(exp_s)))
        errs.append(f"SIG edges differ at #{bad}: got {se[bad:bad + 2]} want {exp_s[bad:bad + 2]}"
                    f" ({len(se)} vs {len(exp_s)} edges)")
    nd = sum(len(m["delays"]) for m in msgs)
    print(f"{len(msgs)} messages, {nd} cycles, {len(ce)} CLK edges, {len(se)} SIG edges, last change {ch[-1][0]}")
    print("OK" if not errs else "FAIL:\n  " + "\n  ".join(errs[:20]))
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
