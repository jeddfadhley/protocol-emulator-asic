#!/usr/bin/env python3
"""Make a copy of an IHP SRAM macro LEF whose Metal4 OBS matches the real
metal where our power stripes cross the macro, after checking the macro GDS.

Why (plain words): each IHP SRAM power column is split in two: VDD! at the
bottom, VDDARRAY! above, with a 6.64 um gap between them. The macro's LEF
puts a Metal4 "keep out" rectangle (OBS) across every gap. Our full-height
VPWR stripes run up these columns (src/pdn_cfg.tcl), so they cross the OBS.
Since LibreLane 3.1.0.dev8, OpenROAD's power checker (PSM) treats any power
shape that overlaps a macro's OBS as a short (PSM-0043) and then refuses the
whole VPWR net (PSM-0069), so no IR-drop report can be produced.

The OBS is only a conservative abstract: the macro GDS has no Metal4 in the
gaps. This script proves that for every gap, then writes a LEF in which the
OBS rectangles have a notch exactly the width of the power column, only in
the gap. Everything else in the LEF (size, pins, other OBS, other layers) is
copied byte for byte. The vendored LEF is not changed.

Checks (the script stops with an error if any fails):
  1. every VDD! column below a gap has a VDDARRAY! column of exactly the same
     x-range above it (so the notch joins two VPWR pins and nothing else);
  2. the GDS (flattened, Metal4 drawing 50/0 and pin 50/2) has no Metal4 in
     the notch, nor within the Metal4 spacing (0.21 um, the LEF value) of it
     to the left or right; above and below the notch are the two VPWR pins;
  3. after the edit, no Metal4 OBS rectangle overlaps a notch.

Usage: tools/sram_obs_notch.py IN.lef IN.gds OUT.lef
"""
import re
import sys

import gdstk

M4 = "Metal4"
M4_GDS = {(50, 0), (50, 2)}
SPACING = 0.21
EPS = 1e-6


def pin_rects(lef, pin):
    """Metal4 RECTs of PIN `pin` (LEF text) as (x0, y0, x1, y1)."""
    m = re.search(r"^  PIN %s\n(.*?)^  END %s\n" % (re.escape(pin), re.escape(pin)), lef, re.S | re.M)
    if not m:
        sys.exit(f"no PIN {pin}")
    out, layer = [], None
    for line in m.group(1).splitlines():
        t = line.split()
        if t[:1] == ["LAYER"]:
            layer = t[1]
        elif t[:1] == ["RECT"] and layer == M4:
            out.append(tuple(float(v) for v in t[1:5]))
    return out


def notches(lef):
    vdd = pin_rects(lef, "VDD!")
    arr = pin_rects(lef, "VDDARRAY!")
    out = []
    for (x0, y0, x1, y1) in vdd:
        above = [r for r in arr if r[1] >= y1 - EPS and abs(r[0] - x0) < EPS and abs(r[2] - x1) < EPS]
        others = [r for r in arr if r[1] >= y1 - EPS and not (abs(r[0] - x0) < EPS and abs(r[2] - x1) < EPS)
                  and r[0] < x1 and r[2] > x0]
        if others:
            sys.exit(f"check 1: VDDARRAY! column {others} only partly above VDD! {x0}..{x1}")
        if not above:
            continue  # a full-height VDD! column: no gap, nothing to notch
        top = min(r[1] for r in above)
        out.append((x0, y1, x1, top))
    return out


def check_gds(gds, cell, notch_list):
    lib = gdstk.read_gds(gds)
    top = [c for c in lib.top_level() if c.name == cell]
    if not top:
        sys.exit(f"no cell {cell} in {gds}")
    flat = top[0].copy(cell + "_flat").flatten()
    polys = [p for p in flat.polygons if (p.layer, p.datatype) in M4_GDS]
    print(f"GDS {gds}: {len(polys)} Metal4 shapes")
    bad = 0
    for (x0, y0, x1, y1) in notch_list:
        # the notch, widened by the spacing left and right (strictly inside
        # in y: the pins it joins start exactly at y0 and y1)
        probe = gdstk.rectangle((x0 - SPACING, y0 + EPS), (x1 + SPACING, y1 - EPS))
        hit = [p for p in polys if gdstk.boolean(p, probe, "and")]
        if hit:
            bad += 1
            print(f"check 2 FAIL notch x {x0}..{x1} y {y0}..{y1}: {len(hit)} Metal4 shape(s)")
        else:
            print(f"check 2 ok   notch x {x0:.3f}..{x1:.3f} y {y0:.3f}..{y1:.3f}: no Metal4 within {SPACING} um")
    if bad:
        sys.exit(f"check 2: {bad} notch(es) have Metal4 in the GDS")


def edit_obs(lef, notch_list):
    head, sep, obs = lef.partition("\n  OBS\n")
    if not sep:
        sys.exit("no OBS")
    lines = obs.split("\n")
    out, layer, n_split = [], None, 0
    for line in lines:
        t = line.split()
        if t[:1] == ["LAYER"]:
            layer = t[1]
        if t[:1] == ["RECT"] and layer == M4:
            rects = [tuple(float(v) for v in t[1:5])]
            for (nx0, ny0, nx1, ny1) in notch_list:
                nxt = []
                for (x0, y0, x1, y1) in rects:
                    if x0 < nx1 - EPS and x1 > nx0 + EPS and y0 < ny1 - EPS and y1 > ny0 + EPS:
                        if y0 < ny0 - EPS or y1 > ny1 + EPS:
                            sys.exit(f"OBS {x0} {y0} {x1} {y1} crosses the notch but is taller than the gap")
                        n_split += 1
                        if x0 < nx0 - EPS:
                            nxt.append((x0, y0, nx0, y1))
                        if x1 > nx1 + EPS:
                            nxt.append((nx1, y0, x1, y1))
                    else:
                        nxt.append((x0, y0, x1, y1))
                rects = nxt
            indent = line[: len(line) - len(line.lstrip())]
            for r in rects:
                out.append(indent + "RECT " + " ".join(f"{v:g}" for v in r) + " ;")
            continue
        out.append(line)
    new = head + sep + "\n".join(out)
    # check 3
    _, _, obs2 = new.partition("\n  OBS\n")
    layer = None
    for line in obs2.split("\n"):
        t = line.split()
        if t[:1] == ["LAYER"]:
            layer = t[1]
        if t[:1] == ["RECT"] and layer == M4:
            x0, y0, x1, y1 = (float(v) for v in t[1:5])
            for (nx0, ny0, nx1, ny1) in notch_list:
                if x0 < nx1 - EPS and x1 > nx0 + EPS and y0 < ny1 - EPS and y1 > ny0 + EPS:
                    sys.exit(f"check 3: OBS {t} still overlaps notch {nx0}..{nx1}")
    return new, n_split


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    lef_in, gds, lef_out = sys.argv[1:]
    lef = open(lef_in).read()
    cell = re.search(r"^MACRO (\S+)", lef, re.M).group(1)
    nl = notches(lef)
    print(f"{cell}: {len(nl)} VDD!/VDDARRAY! gaps")
    check_gds(gds, cell, nl)
    new, n = edit_obs(lef, nl)
    note = (f"# Generated by tools/sram_obs_notch.py from {lef_in.split('/')[-1]} (IHP-Open-PDK).\n"
            f"# Only change: the Metal4 OBS across the {len(nl)} VDD!/VDDARRAY! gaps is notched to\n"
            f"# the power column's width ({n} OBS rectangles split); the GDS has no Metal4 there\n"
            f"# (checked by the script). See docs/v5-layout-notes.md (IR drop, 6 Dec 2026).\n")
    open(lef_out, "w").write(note + new)
    print(f"wrote {lef_out}: {n} OBS rectangles split")


if __name__ == "__main__":
    main()
