#!/usr/bin/env python3
"""Where each block's cells sit on the signed-off Chronium layout (gds run 48222617918), for the layout tour.

Usage: python floorplan_v5.py /path/to/tt_submission/tt_submission /path/to/final.def
Assigns every cell to a block with measure_v5_area.functional_owners (the same netlist matching as
v5-area.json) and places it with the DEF's COMPONENTS. SRAM boxes and pins are exact (DEF); a logic
block's box is the 10th to 90th percentile of its cells' centres, weighted by cell area, so it is
approximate: synthesis flattened the design, and blocks overlap where the placer mixed them.
"""
import argparse
import gzip
import hashlib
import json
import math
import re
from collections import defaultdict
from pathlib import Path

import measure_v5_area as m

LOGIC = ["engine0", "engine1", "engine2", "dma", "mac", "crc", "line", "spi"]
BIN = 24.0      # um, the side of one square of the placement map
SHARE = 0.4     # a square shows a block when that block owns at least this share of the square's cell area


def weighted_percentile(values, weights, q):
    order = sorted(range(len(values)), key=values.__getitem__)
    total, run = sum(weights), 0.0
    for i in order:
        run += weights[i]
        if run >= q * total:
            return values[i]
    return values[order[-1]]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("submission", type=Path)
    ap.add_argument("deffile", type=Path)
    ap.add_argument("--output", type=Path, default=Path(__file__).with_name("v5-floorplan.json"))
    a = ap.parse_args()
    gds, = a.submission.glob("*.gds")
    top, (width, height), sizes, _ = m.layout_footprints(gds, gds.with_suffix(".lef"))
    cells = m.read_netlist(gds.with_suffix(".v"), top)
    tree = m.clock_tree(cells)
    kinds = {n: m.kind_of(n, c.master, tree) for n, c in cells.items()}
    owners = m.functional_owners(cells, kinds)

    raw = a.deffile.read_bytes()
    text = (gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw).decode()
    die = re.search(r"DIEAREA \( 0 0 \) \( (\d+) (\d+) \)", text)
    m.require((int(die[1]), int(die[2])) == (width, height), "DEF and GDS die sizes differ")
    place = {}
    for name, master, x, y, orient in re.findall(
            r"^\s*- (\S+) (\S+) .*?\+ (?:PLACED|FIXED) \( (\d+) (\d+) \) (\w+)", text, re.M):
        place[name.replace("\\", "")] = (master, int(x), int(y), orient)
    missing = [n for n in cells if n not in place]
    m.require(not missing, f"{len(missing)} netlist cells not in the DEF, e.g. {missing[:3]}")

    pts = defaultdict(lambda: ([], [], []))
    nx, ny = math.ceil(width / 1000 / BIN), math.ceil(height / 1000 / BIN)
    grid = defaultdict(lambda: defaultdict(float))     # bin -> owner -> cell area (fill cells left out)
    macros = []
    for name, cell in cells.items():
        master, x, y, _ = place[name]
        w, h = sizes[master]
        block, _ = owners[name]
        if kinds[name] == "macros":
            macros.append({"id": block, "inst": name, "x_um": x / 1000, "y_um": y / 1000,
                           "w_um": w / 1000, "h_um": h / 1000})
        if kinds[name] not in ("macros", "fill"):
            grid[(min(int((x + w / 2) / 1000 / BIN), nx - 1), min(int((y + h / 2) / 1000 / BIN), ny - 1))][block] += w * h
        if block in LOGIC and kinds[name] != "macros":
            xs, ys, ws = pts[block]
            xs.append((x + w / 2) / 1000); ys.append((y + h / 2) / 1000); ws.append(w * h)
    blocks = {}
    for b in LOGIC:
        xs, ys, ws = pts[b]
        tot = sum(ws)
        blocks[b] = {"label": m.FUNCTIONS[b], "cells": len(xs), "cell_area_mm2": round(tot / 1e12, 6),
                     "centroid_um": [round(sum(x * w for x, w in zip(xs, ws)) / tot, 1),
                                     round(sum(y * w for y, w in zip(ys, ws)) / tot, 1)],
                     "box_p10_p90_um": [round(weighted_percentile(xs, ws, 0.1), 1), round(weighted_percentile(ys, ws, 0.1), 1),
                                        round(weighted_percentile(xs, ws, 0.9), 1), round(weighted_percentile(ys, ws, 0.9), 1)]}
    pins = []
    for entry in re.split(r"^\s*- ", text.split("\nPINS", 1)[1].split("END PINS")[0], flags=re.M)[1:]:
        at = re.search(r"\+ (?:PLACED|FIXED) \( (-?\d+) (-?\d+) \)", entry)
        pins.append((entry.split()[0], int(at[1]) / 1000, int(at[2]) / 1000))
    signal = [p for p in pins if p[0] not in ("VGND", "VPWR")]
    m.require(len(pins) == int(re.search(r"^PINS (\d+) ;", text, re.M)[1]), "DEF pin count")
    rows = []
    for iy in range(ny):
        row = ""
        for ix in range(nx):
            areas = grid.get((ix, iy), {})
            tot = sum(areas.values())
            best = max(LOGIC, key=lambda b: areas.get(b, 0))
            row += str(LOGIC.index(best)) if tot and areas.get(best, 0) >= SHARE * tot else "."
        rows.append(row)
    out = {
        "source": {"gds_run": "https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48222617918",
                   "sha256": {gds.name: hashlib.sha256(gds.read_bytes()).hexdigest(),
                              a.deffile.name: hashlib.sha256(raw).hexdigest()}},
        "die_um": [width / 1000, height / 1000],
        "macros": sorted(macros, key=lambda r: r["x_um"]),
        "pins": {"signal_count": len(signal), "y_um": sorted({p[2] for p in signal}),
                 "x_range_um": [min(p[1] for p in signal), max(p[1] for p in signal)],
                 "x_um": sorted(p[1] for p in signal)},
        "blocks": blocks,
        "map": {"bin_um": BIN, "share": SHARE, "nx": nx, "ny": ny, "keys": LOGIC,
                "rows_from_y0": rows},
        "note": "SRAM boxes and pins are exact (DEF). The map marks each 24 um square with the logic block that owns at least "
                "40% of its standard-cell area (fill, decap and tap cells left out), '.' when none does. Logic boxes are the 10th-90th percentile of the area-weighted cell centres "
                "of the cells measure_v5_area.functional_owners assigns to each block: approximate.",
    }
    a.output.write_text(json.dumps(out, indent=1) + "\n")
    for b, v in blocks.items():
        print(f"{b:8} {v['cells']:6} cells  centre {v['centroid_um']}  box {v['box_p10_p90_um']}")
    print("pins", out["pins"])


if __name__ == "__main__":
    main()
