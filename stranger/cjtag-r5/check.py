"""Independent checker for the cJTAG hand-in, written from TASK.md.

    python3 stranger/cjtag/check.py MSGS.json TRACE.txt

Decodes the recorded TCKC (pin 8) / TMSC (pin 0) waveform: escapes,
activation, OScan1 packets, a 1149.1 TAP state machine, and compares the
scans with the messages. Also checks every timing limit TASK.md lists.
"""
import json
import sys

TCK_BIT, TMS_BIT = 8, 0

TAP = {  # state: (next if TMS=0, next if TMS=1)
    "TLR": ("RTI", "TLR"), "RTI": ("RTI", "SDS"),
    "SDS": ("CDR", "SIS"), "CDR": ("SDR", "E1D"), "SDR": ("SDR", "E1D"),
    "E1D": ("PDR", "UDR"), "PDR": ("PDR", "E2D"), "E2D": ("SDR", "UDR"),
    "UDR": ("RTI", "SDS"),
    "SIS": ("CIR", "TLR"), "CIR": ("SIR", "E1I"), "SIR": ("SIR", "E1I"),
    "E1I": ("PIR", "UIR"), "PIR": ("PIR", "E2I"), "E2I": ("SIR", "UIR"),
    "UIR": ("RTI", "SDS"),
}


def load(trace):
    ch = [tuple(int(t, 16) if i else int(t) for i, t in enumerate(l.split())) for l in open(trace)]
    end = ch[-1][0] + 1
    tck, tms = [], []
    for i, (c, v) in enumerate(ch):
        nxt = ch[i + 1][0] if i + 1 < len(ch) else end
        tck += [v >> TCK_BIT & 1] * (nxt - c)
        tms += [v >> TMS_BIT & 1] * (nxt - c)
    return tck, tms


def main():
    msgs = [it["msg"] for it in json.load(open(sys.argv[1]))]
    tck, tms = load(sys.argv[2])
    N = len(tck)
    errs = []
    if tck[0] != 0:
        errs.append("TCKC not low at start")
    if tck[-1] != 0:
        errs.append("TCKC not low at end")
    # high periods [r, f)
    highs = []
    for k in range(1, N):
        if tck[k] and not tck[k - 1]:
            r = k
        if not tck[k] and tck[k - 1]:
            highs.append((r, k))
    if tck[-1]:
        errs.append("ends high")
    for i, (r, f) in enumerate(highs):
        if f - r < 2:
            errs.append(f"high {i} only {f - r} clocks")
        if i and r - highs[i - 1][1] < 2:
            errs.append(f"low before high {i} only {r - highs[i - 1][1]} clocks")
        if i and r - highs[i - 1][0] < 5:
            errs.append(f"period before high {i} only {r - highs[i - 1][0]} clocks")
        if tms[r] != tms[r - 1]:
            errs.append(f"TMSC changes on rising clock {r}")
    if highs and highs[0][0] < 2:
        errs.append("first rise too early")

    def edges(r, f):
        return [k for k in range(r + 1, f) if tms[k] != tms[k - 1]]

    # escapes
    e0, e1 = edges(*highs[0]), edges(*highs[1])
    if len(e0) < 8:
        errs.append(f"reset escape has {len(e0)} edges")
    if len(e1) != 6:
        errs.append(f"selection escape has {len(e1)} edges")
    for (r, f), e in ((highs[0], e0), (highs[1], e1)):
        pts = [r] + e + [f]
        if min(b - a for a, b in zip(pts, pts[1:])) < 2:
            errs.append(f"escape at {r}: spacing {pts}")
        if tms[f] != tms[f - 1]:
            errs.append(f"TMSC change at end of escape {r}")
    for i, (r, f) in enumerate(highs[2:], 2):
        if edges(r, f):
            errs.append(f"TMSC edge while TCKC high in cycle {i} at {edges(r, f)}")
    bits = [tms[r] for r, f in highs[2:]]
    act = bits[:12]
    if act != [0, 0, 1, 1, 0, 0, 0, 1, 0, 0, 1, 0]:
        errs.append(f"activation bits {act}")
    pk = bits[12:]
    if len(pk) % 3:
        errs.append(f"{len(pk)} cycles after activation: not whole packets")
    st, scans, cur, ir = "TLR", [], [], None
    reached_rti = False
    for p in range(len(pk) // 3):
        ntdi, tmsb, tdo = pk[3 * p: 3 * p + 3]
        if tdo != 1:
            errs.append(f"packet {p}: TDO bit reads 0")
        tdi = 1 - ntdi
        if st in ("SDR", "SIR"):
            cur.append(tdi)
        if st in ("PDR", "PIR", "E2D", "E2I"):
            errs.append(f"packet {p}: pause state {st}")
        nxt = TAP[st][tmsb]
        if st == "RTI":
            reached_rti = True
        if nxt in ("CDR", "CIR"):
            cur, ir = [], nxt == "CIR"
            if not reached_rti:
                errs.append("scan before reaching RTI")
        if nxt in ("UDR", "UIR"):
            scans.append({"ir": int(ir), "len": len(cur),
                          "tdi": sum(b << i for i, b in enumerate(cur))})
        st = nxt
    if st != "RTI":
        errs.append(f"ends in TAP state {st}")
    want = [{"ir": int(m["ir"]), "len": int(m["len"]), "tdi": int(m["tdi"])} for m in msgs]
    if scans != want:
        errs.append(f"scans differ: got {len(scans)}, want {len(want)}")
        for a, b in zip(scans, want):
            if a != b:
                errs.append(f"  got {a} want {b}")
                break
    if N > 4_000_000:
        errs.append(f"{N} clocks")
    periods = [b[0] - a[0] for a, b in zip(highs, highs[1:])]
    print(f"{N} clocks, {len(highs)} TCKC cycles, {len(pk)//3} packets, {len(scans)} scans; "
          f"min high {min(f - r for r, f in highs)}, min period {min(periods)}")
    print("OK" if not errs else "\n".join(["FAIL"] + errs[:20]))
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
