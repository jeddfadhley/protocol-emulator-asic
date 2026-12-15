"""Independent checker for a run_handin.py trace, written from TASK.md only.

    python3 check_trace.py MSGS.json TRACE.txt

Decodes D0 (pin 8) / D1 (pin 9) into frames, checks every limit TASK.md
lists, and compares the decoded frames with what the messages require.
"""
import json
import sys

CLK_US = 0.02                      # 50 MHz
D0, D1 = 8, 9


def expected_bits(m):
    f, fc, cn = m["format"], m["facility"], m["card"]
    nfc = 8 if f == 26 else 16
    data = [(fc >> (nfc - 1 - i)) & 1 for i in range(nfc)] + [(cn >> (15 - i)) & 1 for i in range(16)]
    h = len(data) // 2
    p1 = sum(data[:h]) % 2              # even
    p2 = 1 - sum(data[h:]) % 2          # odd
    return [p1] + data + [p2]


def main():
    msgs = [it["msg"] for it in json.load(open(sys.argv[1]))]
    ch = [tuple(int(x, 16) if i else int(x) for i, x in enumerate(l.split())) for l in open(sys.argv[2])]
    errs = []
    if ch[0][0] != 0:
        errs.append("trace does not start at clock 0")
    lv = lambda v, p: (v >> p) & 1
    if not (lv(ch[0][1], D0) and lv(ch[0][1], D1)):
        errs.append("lines not high at clock 0")
    pulses = []                          # (start, end, bit)
    open_ = {D0: None, D1: None}
    prev = ch[0][1]
    for t, v in ch[1:]:
        if not lv(v, D0) and not lv(v, D1):
            errs.append(f"both low at clock {t}")
        for p, bit in ((D0, 0), (D1, 1)):
            if lv(prev, p) and not lv(v, p):
                open_[p] = t
            elif not lv(prev, p) and lv(v, p):
                pulses.append((open_[p], t, bit))
                open_[p] = None
        prev = v
    if not (lv(prev, D0) and lv(prev, D1)):
        errs.append("a line is low at the end")
    pulses.sort()
    frames, cur = [], []
    for p in pulses:
        if cur and (p[0] - cur[-1][0]) * CLK_US > 20_000:
            frames.append(cur)
            cur = []
        cur.append(p)
    if cur:
        frames.append(cur)
    tpw = [(e - s) * CLK_US for s, e, _ in pulses]
    tpi = []
    for fr in frames:
        tpi += [(b[0] - a[0]) * CLK_US for a, b in zip(fr, fr[1:])]
    gaps = [(b[0][0] - a[-1][1]) * CLK_US for a, b in zip(frames, frames[1:])]
    for w in tpw:
        if not 20 <= w <= 100:
            errs.append(f"Tpw {w} us")
    for i in tpi:
        if not 200 <= i <= 20_000:
            errs.append(f"Tpi {i} us")
    for g in gaps:
        if g < 50_000:
            errs.append(f"gap {g} us")
    if len(frames) != len(msgs):
        errs.append(f"{len(frames)} frames for {len(msgs)} messages")
    for k, (fr, m) in enumerate(zip(frames, msgs)):
        got = [b for _, _, b in fr]
        exp = expected_bits(m)
        if got != exp:
            errs.append(f"frame {k} {m}: got {''.join(map(str, got))} want {''.join(map(str, exp))}")
    print(f"{len(frames)} frames, {len(pulses)} pulses")
    print(f"Tpw us: {min(tpw):.3f}..{max(tpw):.3f}; Tpi us: {min(tpi):.3f}..{max(tpi):.3f}; "
          f"gaps ms: {min(gaps) / 1000 if gaps else 0:.3f}..{max(gaps) / 1000 if gaps else 0:.3f}")
    print("first edge at clock", pulses[0][0] if pulses else None, "| last change at", ch[-1][0])
    print("OK" if not errs else "ERRORS:\n  " + "\n  ".join(errs[:30]))
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
