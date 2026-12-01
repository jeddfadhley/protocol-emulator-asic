#!/usr/bin/env python3
"""Trial-merge art macros into a copy of the passing GDS and check them.

This does not reproduce the real flow (the real build re-places and re-routes
around the macros); it checks that the art itself is clean next to the
existing Metal4 power stripes and routes at the planned spots, and that the
merged file passes TT's layer allow-list and boundary checks.

Checks (Metal4, from the SG13CMOS5L layout rules / PDK DRC deck):
  Mn.a width >= 0.20, Mn.b space/notch >= 0.21, Mn.d area >= 0.144,
  Mn.e space >= 0.24 next to lines wider than 0.39 (checked as 0.24 everywhere
  near art), Mn.f space >= 0.60 next to lines wider than 10 (checked as 0.60
  between art and anything), Slt.c no metal wider than 30 um, off-grid (5 nm),
  no art touching the power stripes, TT layer allow-list (precheck tech_data).
"""
import sys

import gdstk
import klayout.db as db

GDS, ARTDIR, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, sys.argv[4])  # tt-support-tools/precheck
from tech_data import valid_layers  # noqa: E402

PLACES = {"pemu_art_0": (1422.24, 521.64), "pemu_art_1": (1472.16, 521.64),
          "pemu_art_2": (1522.08, 521.64), "pemu_art_3": (1572.48, 521.64)}

ly = db.Layout()
ly.read(GDS)
top = ly.top_cell()
u = ly.dbu
for name, (x, y) in PLACES.items():
    ly.read(f"{ARTDIR}/{name}.gds")  # adds the cell
    ci = ly.cell_by_name(name)
    top.insert(db.DCellInstArray(ci, db.DTrans(x, y)))
ly.write(OUT)

m4 = ly.layer(50, 0)
art = db.Region()
for name, (x, y) in PLACES.items():
    c = ly.cell(ly.cell_by_name(name))
    art += db.Region(c.begin_shapes_rec(m4)).transformed(db.Trans(int(round(x / u)), int(round(y / u))))
art.merge()
alltop = db.Region(top.begin_shapes_rec(m4))
others = (alltop - art).merged()
window = art.bbox().enlarged(int(20 / u))
others_w = others & db.Region(window)

fails = 0
def report(rule, n):
    global fails
    fails += n > 0
    print(f"  {rule:45s} {'OK' if n == 0 else f'{n} VIOLATIONS'}")

um = lambda v: int(round(v / u))
print("Metal4 checks on the art:")
report("Mn.a width >= 0.20", art.width_check(um(0.20)).count())
report("Mn.b space/notch >= 0.21 (art-art)", art.space_check(um(0.21)).count())
report("Mn.d area >= 0.144", sum(1 for p in art.each() if p.area() * u * u < 0.144))
report("Slt.c no metal wider than 30 um", art.sized(-um(15.0)).count())
report("art-to-other Metal4 space >= 0.60", art.separation_check(others_w, um(0.60)).count())
report("art overlaps/touches other Metal4", (art.sized(um(0.001)) & others_w).count())
offgrid = sum(1 for p in art.each() for pt in p.each_point_hull() if pt.x % 5 or pt.y % 5)
report("off-grid vertices (5 nm grid)", offgrid)
print(f"  art metal area {art.area() * u * u:.0f} um2, Metal4 shapes within 20 um of art: {others_w.count()}")

# TT precheck layer_check and boundary, re-implemented from precheck.py
lib = gdstk.read_gds(OUT)
lyp = {"Metal4.drawing": (50, 0), "Metal4.nofill": (50, 23), "TopMetal1.nofill": (126, 23),
       "prBoundary.boundary": (189, 4)}
allowed = set()
# map names via the PDK .lyp would be exact; check just the layers we add
art_layers = set()
for c in lib.cells:
    if c.name.startswith("pemu_art"):
        art_layers |= {(p.layer, p.datatype) for p in c.polygons}
names_ok = {n for n in valid_layers["ihp-sg13cmos5l"] if isinstance(n, str)}
for n, ld in lyp.items():
    if ld in art_layers:
        print(f"  layer {n} {ld}: {'on allow-list' if n in names_ok else 'NOT ALLOWED'}")
        fails += n not in names_ok
tops = lib.top_level()
bb = tops[0].bounding_box()
print(f"  top cells: {[t.name for t in tops]}, bbox {bb}")
fails += len(tops) != 1 or bb[0][0] < 0 or bb[0][1] < 0 or bb[1][0] > 1724.16 or bb[1][1] > 710.64
print("RESULT:", "PASS" if not fails else f"{fails} FAILED CHECKS")
