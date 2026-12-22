#!/usr/bin/env python3
"""Scale every wire resistance and capacitance of a SPEF (silicon checks, 21 Dec 2026).

The PDK gives one RC extraction corner (nom), so RC variation is modelled by
scaling the extracted parasitics: every *CAP value (ground and coupling) and every
*D_NET total by C, every *RES value by R. Pin capacitances of the cells are in the
Liberty, not here, and do not change.

  python3 spef_scale.py IN.spef OUT.spef R_SCALE C_SCALE
"""
import sys


def main():
    src, dst, rs, cs = sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4])
    sec = None
    n = {"cap": 0, "res": 0, "net": 0}
    with open(src) as f, open(dst, "w") as o:
        for line in f:
            if line.startswith("*"):
                t = line.split()
                k = t[0]
                if k == "*D_NET" and len(t) == 3:
                    line = f"*D_NET {t[1]} {float(t[2]) * cs:.6g}\n"; n["net"] += 1
                sec = {"*CAP": "cap", "*RES": "res"}.get(k, None if k in ("*CONN", "*END", "*D_NET", "*INDUC") else sec)
                o.write(line)
                continue
            if sec in ("cap", "res"):
                t = line.split()
                if len(t) in (3, 4) and t[0].isdigit():
                    s = cs if sec == "cap" else rs
                    t[-1] = f"{float(t[-1]) * s:.6g}"
                    line = " ".join(t) + "\n"; n[sec] += 1
            o.write(line)
    print(f"{dst}: R x{rs}, C x{cs}: {n['net']} nets, {n['cap']} capacitances, {n['res']} resistances")


if __name__ == "__main__":
    main()
