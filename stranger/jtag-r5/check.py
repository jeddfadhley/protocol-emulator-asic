"""Independent check of a run_handin.py trace against TASK.md (JTAG).

    python3 stranger/jtag/check.py MSGS.json TRACE.txt

Expands the change list to one sample per clock, finds rising TCK edges,
runs the IEEE 1149.1 TAP state machine on the sampled TMS, collects the TDI
bits shifted in Shift-IR/Shift-DR, and checks every timing limit.
"""
import json
import sys

TCK, TMS, TDI, TDO = 8, 9, 10, 0

NEXT = {  # state: (next if TMS=0, next if TMS=1)
    "TLR": ("RTI", "TLR"), "RTI": ("RTI", "SELDR"),
    "SELDR": ("CAPDR", "SELIR"), "CAPDR": ("SHDR", "EX1DR"), "SHDR": ("SHDR", "EX1DR"),
    "EX1DR": ("PAUDR", "UPDR"), "PAUDR": ("PAUDR", "EX2DR"), "EX2DR": ("SHDR", "UPDR"),
    "UPDR": ("RTI", "SELDR"),
    "SELIR": ("CAPIR", "TLR"), "CAPIR": ("SHIR", "EX1IR"), "SHIR": ("SHIR", "EX1IR"),
    "EX1IR": ("PAUIR", "UPIR"), "PAUIR": ("PAUIR", "EX2IR"), "EX2IR": ("SHIR", "UPIR"),
    "UPIR": ("RTI", "SELDR"),
}


def main():
    msgs = [it["msg"] for it in json.load(open(sys.argv[1]))]
    ch = [tuple(int(t, 16) if i else int(t) for i, t in enumerate(l.split()))
          for l in open(sys.argv[2])]
    end = ch[-1][0] + 1
    s = []
    for i, (c, v) in enumerate(ch):
        nxt = ch[i + 1][0] if i + 1 < len(ch) else end
        s += [v] * (nxt - c)
    bit = lambda k, p: (s[k] >> p) & 1
    errs = []
    rises = [k for k in range(1, len(s)) if bit(k, TCK) and not bit(k - 1, TCK)]
    falls = [k for k in range(1, len(s)) if not bit(k, TCK) and bit(k - 1, TCK)]
    if bit(0, TCK):
        errs.append("TCK high at clock 0")
    for a, b in zip(rises, rises[1:]):
        if b - a < 5:
            errs.append(f"period {b - a} clocks at {a}")
    for r in rises:
        f = next((f for f in falls if f > r), None)
        if f is None:
            errs.append(f"TCK never falls after {r}")
        elif f - r < 2:
            errs.append(f"high {f - r} at {r}")
        # setup/hold: TMS, TDI unchanged at the rise clock
        for p in (TMS, TDI):
            if bit(r, p) != bit(r - 1, p):
                errs.append(f"pin {p} changes with rise at {r}")
    if any(not (v & 1) for v in s):
        errs.append("TDO (uio 0) pulled low: driven?")
    for f in falls:
        r = next((r for r in rises if r > f), None)
        if r is not None and r - f < 2:
            errs.append(f"low {r - f} at {f}")
    if bit(len(s) - 1, TCK):
        errs.append("TCK high at end")
    # TDO (uio 0) never driven: oe not visible in trace; pin value should stay pulled up
    if len(rises) < 5 or any(not bit(r, TMS) for r in rises[:5]):
        errs.append("first five rises are not TMS=1")
    st, scans, cur, visited = "?", [], None, []
    for i, r in enumerate(rises):
        tms, tdi = bit(r, TMS), bit(r, TDI)
        if st == "?":
            st = "TLR" if i == 4 else "?"
            continue
        if st in ("SHDR", "SHIR"):
            cur[1].append(tdi)
        nst = NEXT[st][tms]
        if nst in ("PAUDR", "PAUIR", "TLR") and st != "TLR":
            errs.append(f"went to {nst} at {r}")
        if nst in ("SHDR", "SHIR") and st.startswith("CAP"):
            cur = ("IR" if nst == "SHIR" else "DR", [])
        if nst.startswith("UP"):
            scans.append(cur)
        st = nst
    if st not in ("RTI", "UPDR", "UPIR"):
        errs.append(f"ends in {st}")
    got = [{"reg": r, "bits": len(b), "tdi": sum(x << k for k, x in enumerate(b))} for r, b in scans]
    want = [{"reg": m["reg"], "bits": m["bits"], "tdi": m["tdi"]} for m in msgs]
    if got != want:
        errs.append(f"scans differ: got {len(got)}, want {len(want)}")
        for k, (g, w) in enumerate(zip(got, want)):
            if g != w:
                errs.append(f"  #{k}: got {g} want {w}")
                break
    print(f"{len(s)} clocks, {len(rises)} rising edges, {len(got)} scans, "
          f"min period {min((b - a for a, b in zip(rises, rises[1:])), default=0)}")
    print("OK" if not errs else "ERRORS:\n" + "\n".join(errs[:20]))
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
