#!/usr/bin/env python3
"""A small crop of the routed layout for the Verification page's layout rung (docs/site/scrolly.py vis_layout).

    python3 docs/figures/make_layout_crop.py path/to/chronium.gds

Reads the submission GDS (gdstk) and writes docs/figures/v5-layout-crop.json: inside one window of the core, the
outlines of the placed standard cells, the Metal2 and Metal3 routing shapes clipped to the window, and the Via2
positions. Real shapes only; nothing is drawn that is not in the file. The window is the one the layer-stack render
uses (centre x 275.8, y 355.3 um). The GDS is not in this repository: the JSON records which file it came from.
"""
import json
import sys
from pathlib import Path

import gdstk

CX, CY, W, H = 275.8, 355.3, 46.0, 20.0
X0, Y0, X1, Y1 = CX - W / 2, CY - H / 2, CX + W / 2, CY + H / 2
METAL2, METAL3 = 10, 30
SKIP = ("VIA", "sg13cmos5l_fill", "sg13cmos5l_decap")      # not logic: vias, filler, decoupling


def clip(box):
    (ax, ay), (bx, by) = box
    ax, ay, bx, by = max(ax, X0), max(ay, Y0), min(bx, X1), min(by, Y1)
    if bx - ax <= 0 or by - ay <= 0:
        return None
    return [round(ax - X0, 3), round(Y1 - by, 3), round(bx - ax, 3), round(by - ay, 3)]    # x, y from the top, w, h


def main(path):
    top = max(gdstk.read_gds(path).top_level(), key=lambda c: len(c.references))
    near = lambda x, y, m: X0 - m <= x <= X1 + m and Y0 - m <= y <= Y1 + m
    cells, vias = [], []
    for r in top.references:
        if not near(*r.origin, 12):
            continue
        name = r.cell.name
        if name.startswith("VIA_Via2"):
            if near(*r.origin, 0):
                vias.append([round(r.origin[0] - X0, 3), round(Y1 - r.origin[1], 3)])
        elif not name.startswith(SKIP):
            box = clip(r.bounding_box())
            if box:
                cells.append(box)
    wires = {METAL2: [], METAL3: []}
    boxes = []                                   # (layer, box): polygons, and each straight run of a routing path
    for p in top.polygons:
        if p.layer in wires:
            assert len(p.points) == 4, "routing polygons are rectangles"
            boxes.append((p.layer, p.bounding_box()))
    for path_ in top.paths:
        layer = path_.layers[0]
        if layer not in wires:
            continue
        pts, half = path_.spine(), path_.widths()[0][0] / 2
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            assert ax == bx or ay == by, "routing runs are horizontal or vertical"
            boxes.append((layer, ((min(ax, bx) - half, min(ay, by) - half), (max(ax, bx) + half, max(ay, by) + half))))
    for layer, box in boxes:
        if box[1][0] < X0 or box[0][0] > X1 or box[1][1] < Y0 or box[0][1] > Y1:
            continue
        wires[layer].append(clip(box))
    out = {"source": Path(path).name, "window_um": [X0, Y0, X1, Y1], "size_um": [W, H], "cells": sorted(cells),
           "metal2": sorted(w for w in wires[METAL2] if w), "metal3": sorted(w for w in wires[METAL3] if w), "via2": sorted(vias)}
    Path(__file__).with_name("v5-layout-crop.json").write_text(json.dumps(out, separators=(",", ":")) + "\n")
    print({k: len(v) for k, v in out.items() if isinstance(v, list)})


if __name__ == "__main__":
    main(sys.argv[1])
