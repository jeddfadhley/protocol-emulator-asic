"""Data for the landing page's 3D layer view (docs/site/chip3d.js): one coverage sheet per drawn layer of the
signed-off GDS, the region outlines, and a manifest with hashes.

    python3 tools/chip3d_prep.py <tt_um_jeddfadhley_protocol_emu.gds> [out_dir=docs/media/chip3d]

The GDS is the tt_submission artifact of gds run 48342849016 (lock commit 05ab6850). The tag v5-final (f730c7fc)
changes no file under src/ from that commit, so this is the v5-final layout; the script records the check.
Get it with:  gh run download 48342849016 -n tt_submission

Each sheet is the fraction of every pixel that the layer's shapes cover (area-averaged: rasterised at 6144 px across and box-filtered
to 1024 and 1536 px), drawn over the whole die. At full-die framing a Metal1 wire (0.16 um) is far below one pixel,
so a sheet is a picture of the layer, not its wires. The raw coverage arrays are hashed before WebP encoding, so a
different encoder build does not look like a changed layout.

The rasteriser is ported from render3d/explode_prep.py in the project's private render repo (same author, same
method; only the parts needed here are kept). Layer numbers: IHP SG13G2/SG13CMOS5L layer map, datatype 0 = drawing.
Heights: IHP back-end cross-section, rounded (um above the silicon surface), used only to space the sheets.
"""
import hashlib
import io
import json
import platform
import subprocess
import sys
import time
from pathlib import Path

import gdstk
import numpy as np
import PIL
from PIL import Image, ImageDraw, features

Image.MAX_IMAGE_PIXELS = None
ROOT = Path(__file__).resolve().parent.parent

GDS_RUN = "48342849016"
GDS_COMMIT = "05ab6850b6dcfddf8e9023e090f508e95d65de35"
TAG, TAG_COMMIT = "v5-final", "f730c7fccadff6b66e1640b7819f0046c6c9422f"
GDS_SHA256 = "620bb36104ca4d12d0e1893b29f9f006f4b938bf2430357e9aaa0ab5033093e3"   # also checked by docs/layout-eq.md

# name, (layer, datatype), z of the bottom (um), thickness (um), colour (the site's layer key, docs/site/front.py LAYERS), key name
LAYERS = [
    ("NWell",   (31, 0), 0.00, 0.00, "#3A3150", "Active"),
    ("Activ",   (1, 0),  0.00, 0.40, "#6A5AE0", "Active"),
    ("GatPoly", (5, 0),  0.40, 0.16, "#FF8095", "Polysilicon"),
    ("Cont",    (6, 0),  0.40, 0.64, "#E9E7EC", "Contacts and vias"),
    ("Metal1",  (8, 0),  1.04, 0.42, "#C9A0FF", "Metal1"),
    ("Via1",    (19, 0), 1.46, 0.54, "#E9E7EC", "Contacts and vias"),
    ("Metal2",  (10, 0), 2.00, 0.49, "#FF7AC8", "Metal2"),
    ("Via2",    (29, 0), 2.49, 0.54, "#E9E7EC", "Contacts and vias"),
    ("Metal3",  (30, 0), 3.03, 0.49, "#FF8A5A", "Metal3"),
    ("Via3",    (49, 0), 3.52, 0.54, "#E9E7EC", "Contacts and vias"),
    ("Metal4",  (50, 0), 4.06, 0.49, "#FFAA55", "Metal4"),
]
# In the PDK but not drawn in a Tiny Tapeout tile (the shuttle's frame adds them): checked absent, not shown.
ABSENT = {"Via4": (66, 0), "Metal5": (67, 0), "TopVia1": (125, 0), "TopMetal1": (126, 0),
          "TopVia2": (133, 0), "TopMetal2": (134, 0)}
PIN_SHAPE, PIN_LABEL = (50, 2), (50, 25)
RASTER_W = 3072                            # rasterised at this width (twice that, averaged), then box-reduced to the tiers
BASE_W, HI_W, HI_COUNT = 1024, 1536, 5     # every sheet at 1024 px; the five with the most shapes also at 1536 (desktop, on zoom)
WEBP_Q = {BASE_W: 70, HI_W: 50}           # measured 11 Dec: 2048 px at quality 82 was 5 MB for the eleven sheets

t0 = time.time()


def log(*a):
    print(f"[{time.time() - t0:6.1f}s]", *a, flush=True)


def raster(polys, w, h, s, ss=2, chunk=200000):
    """Coverage (uint8) of polygons (um, origin lower left) on a w x h grid, s px per um, drawn at ss times the size
    and averaged. Axis-aligned rectangles are sampled at pixel centres (area right on average); other shapes use PIL's
    polygon fill. (Port of explode_prep.raster.)"""
    im = Image.new("L", (w * ss, h * ss), 0)
    d = ImageDraw.Draw(im)
    for a in range(0, len(polys), chunk):
        part = polys[a:a + chunk]
        counts = np.fromiter((len(p) for p in part), np.int64, len(part))
        xy = np.concatenate(part) * (s * ss)
        xy[:, 1] = h * ss - xy[:, 1]
        starts = np.concatenate([[0], np.cumsum(counts)[:-1]])
        four = np.flatnonzero(counts == 4)
        q = xy[(starts[four][:, None] + np.arange(4)).ravel()].reshape(-1, 4, 2)
        lo, hi = q.min(1), q.max(1)
        isrect = (((q == lo[:, None]) | (q == hi[:, None])).all((1, 2))) if len(q) else np.zeros(0, bool)
        rect = np.zeros(len(part), bool)
        rect[four[isrect]] = True
        r = np.concatenate([np.ceil(lo[isrect] - 0.5), np.ceil(hi[isrect] - 0.5) - 1], 1).astype(np.int64)
        for x0, y0, x1, y1 in r[(r[:, 2] >= r[:, 0]) & (r[:, 3] >= r[:, 1])].tolist():
            d.rectangle((x0, y0, x1, y1), fill=255)
        flat = xy.ravel().tolist()
        for b, c in zip(starts[~rect].tolist(), counts[~rect].tolist()):
            d.polygon(flat[2 * b:2 * (b + c)], fill=255)
    return np.asarray(im.reduce(ss) if ss > 1 else im)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def raw_hash(a):
    return sha(f"{a.shape[1]}x{a.shape[0]}:".encode() + np.ascontiguousarray(a).tobytes())


def webp(a, q):
    buf = io.BytesIO()
    Image.fromarray(a).convert("RGB").save(buf, "WEBP", quality=q, method=6)
    return buf.getvalue()


def boundary(rows, ch, b):
    """Outline segments (um) of the squares marked ch in a bin map (rows from y = 0 up): every square edge that
    does not border another marked square."""
    ny, nx = len(rows), len(rows[0])
    on = lambda x, y: 0 <= x < nx and 0 <= y < ny and rows[y][x] == ch
    seg = []
    for y in range(ny):
        for x in range(nx):
            if not on(x, y):
                continue
            if not on(x, y - 1): seg.append([x * b, y * b, (x + 1) * b, y * b])
            if not on(x, y + 1): seg.append([x * b, (y + 1) * b, (x + 1) * b, (y + 1) * b])
            if not on(x - 1, y): seg.append([x * b, y * b, x * b, (y + 1) * b])
            if not on(x + 1, y): seg.append([(x + 1) * b, y * b, (x + 1) * b, (y + 1) * b])
    return seg


def same_src():
    """True when the tag changes nothing under src/ since the commit the GDS was built from (None without git)."""
    try:
        r = subprocess.run(["git", "diff", "--quiet", GDS_COMMIT, TAG_COMMIT, "--", "src"], cwd=ROOT, capture_output=True)
        return {0: True, 1: False}.get(r.returncode)
    except OSError:
        return None


def main(gds, out=ROOT / "docs/media/chip3d"):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    data = Path(gds).read_bytes()
    gds_sha = sha(data)
    if gds_sha != GDS_SHA256:
        log(f"WARNING: GDS sha256 {gds_sha} is not the signed-off file {GDS_SHA256}")
    lib = gdstk.read_gds(gds)
    top = lib.top_level()[0]
    (x0, y0), (x1, y1) = top.bounding_box()
    W, H = x1 - x0, y1 - y0
    log(f"read {gds}: {top.name} {W:.2f} x {H:.2f} um, sha256 {gds_sha[:12]}")
    absent = {n: len(top.get_polygons(layer=k[0], datatype=k[1])) for n, k in ABSENT.items()}
    assert not any(absent.values()), absent

    files, layers = {}, []
    sizes = {}
    for name, k, zb, th, col, key in LAYERS:
        polys = [p.points - (x0, y0) for p in top.get_polygons(layer=k[0], datatype=k[1])]
        log(f"{name}: {len(polys)} shapes")
        hi = raster(polys, RASTER_W, int(round(H * RASTER_W / W)), RASTER_W / W) if polys else None
        layers.append({"name": name, "gds": list(k), "z": zb, "t": th, "color": col, "key": key, "shapes": len(polys)})
        sizes[name] = hi
        del polys
    keep = [L for L in layers if L["shapes"]]
    hi_set = {L["name"] for L in sorted(keep, key=lambda L: -L["shapes"])[:HI_COUNT]}
    for L in keep:
        full = sizes[L["name"]]
        L["sheet_mean"] = round(float(full.mean()) / 255, 4)   # mean of the sheet, not an exact area (pixel-centre sampling)
        L["raw_sha256"], L["files"] = {}, {}
        for w in [BASE_W] + ([HI_W] if L["name"] in hi_set else []):
            a = np.asarray(Image.fromarray(full).reduce(RASTER_W // w))
            fn = f"{L['name'].lower()}-{w}.webp"
            files[fn] = webp(a, WEBP_Q[w])
            L["files"][str(w)] = fn
            L["raw_sha256"][str(w)] = raw_hash(a)
        log(f"{L['name']}: sheet mean {L["sheet_mean"]:.1%}, " + ", ".join(f"{w} px {len(files[f]) / 1024:.0f} KB" for w, f in L["files"].items()))
    for L in layers:
        sizes.pop(L["name"], None)
    layers = keep

    # ---- regions ----
    macros = []
    for r in top.references:
        if r.cell.name.startswith("RM_"):
            (a, b), (c, d) = r.bounding_box()
            macros.append({"cell": r.cell.name, "box": [round(a - x0, 3), round(b - y0, 3), round(c - x0, 3), round(d - y0, 3)]})
    macros.sort(key=lambda m: m["box"][0])
    plan = json.loads((ROOT / "docs/figures/v5-floorplan.json").read_text())
    # The floorplan's macro boxes (from the DEF) must be the GDS placements: the abstract's outline sits inside the GDS box.
    for m in plan["macros"]:
        g = min(macros, key=lambda g: abs(g["box"][0] - m["x_um"]) + abs(g["box"][1] - m["y_um"]))
        assert abs(g["box"][0] - m["x_um"]) < 1 and abs(g["box"][2] - m["x_um"] - m["w_um"]) < 1, (m, g)
        g["id"] = m["id"]
    shapes = top.get_polygons(layer=PIN_SHAPE[0], datatype=PIN_SHAPE[1])
    pins = []
    for lab in top.labels:
        if (lab.layer, lab.texttype) != PIN_LABEL or lab.text in ("VPWR", "VGND"):
            continue
        hit = [p for p in shapes if gdstk.inside([lab.origin], p)[0]]
        (a, b), (c, d) = hit[0].bounding_box() if hit else ((lab.origin[0], lab.origin[1]),) * 2
        pins.append({"name": lab.text, "box": [round(a - x0, 3), round(b - y0, 3), round(c - x0, 3), round(d - y0, 3)]})
    pins.sort(key=lambda p: p["box"][0])
    assert len(pins) == plan["pins"]["signal_count"], len(pins)
    grid = plan["map"]
    engines = {e: boundary(grid["rows_from_y0"], str(grid["keys"].index(e)), grid["bin_um"]) for e in ("engine0", "engine1", "engine2")}
    regions = {"memories": macros, "pins": pins, "engines": engines,
               "engines_note": "Approximate: squares where one engine owns 40% of the cell area, from netlist matching (tour.py)",
               "engines_source": "docs/figures/v5-floorplan.json (DEF of gds run 48222617918, whose GDS equals this one apart from timestamps)"}
    files["regions.json"] = json.dumps(regions, separators=(",", ":")).encode()

    manifest = {
        "what": "Coverage sheets of Chronium's signed-off layout for docs/site/chip3d.js. Made by tools/chip3d_prep.py.",
        "tag": TAG, "tag_commit": TAG_COMMIT, "gds_run": GDS_RUN, "gds_commit": GDS_COMMIT,
        "src_unchanged_gds_commit_to_tag": same_src(),
        "gds": "tt_submission/tt_um_jeddfadhley_protocol_emu.gds", "gds_sha256": gds_sha,
        "top": top.name, "die_um": [round(W, 3), round(H, 3)],
        "tools": {"python": platform.python_version(), "gdstk": gdstk.__version__, "numpy": np.__version__,
                  "Pillow": PIL.__version__, "libwebp": features.version("webp")},
        "sheet": {"raster_width": RASTER_W, "widths": [BASE_W, HI_W], "hi_layers": sorted(hi_set), "webp_quality": {str(k): v for k, v in WEBP_Q.items()}, "supersample": 2,
                  "value": "fraction of the pixel covered by the layer, 0-255"},
        "height": {"closed_scale": 20, "lifted_gap_um": 70,
                   "note": "Real heights are multiplied by closed_scale; the slider moves each sheet towards an even gap. "
                           "Sheets are flat pictures. The slab under them is drawn, not data."},
        "absent_layers": sorted(ABSENT), "layers": layers,
    }
    files["chip3d.json"] = json.dumps(manifest, indent=1).encode()
    for fn, b in files.items():
        (out / fn).write_bytes(b)
    # The stills (poster-normal.webp, poster-pixel.webp) are screenshots of chip3d.js at its opening pose in headless
    # Chrome, taken after this script has run; they are hashed here too when present.
    for f in sorted(out.glob("poster-*.webp")):
        files.setdefault(f.name, f.read_bytes())
    (out / "SHA256SUMS").write_text("".join(f"{sha(b)}  {fn}\n" for fn, b in sorted(files.items())))
    base = sum(len(files[L["files"][str(BASE_W)]]) for L in layers)
    hi = sum(len(files[L["files"][str(HI_W)]]) for L in layers if str(HI_W) in L["files"])
    log(f"sheets at {BASE_W}: {base / 1024:.0f} KB; at {HI_W}: {hi / 1024:.0f} KB; regions {len(files['regions.json']) / 1024:.1f} KB")


if __name__ == "__main__":
    main(*sys.argv[1:3])
