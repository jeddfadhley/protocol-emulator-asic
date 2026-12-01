#!/usr/bin/env python3
"""Turn a 1-bit picture into Tiny Tapeout art macros for IHP SG13CMOS5L.

The art goes on Metal4 (50/0), the top layer a CMOS5L project may use.
The project's Metal4 power stripes run the full height every 50 um, with
43.8 um between pairs, so the picture is cut into vertical panels that each
fit between two stripe pairs. Each panel becomes its own macro (GDS + LEF);
the stripes run in the gaps between panels.

Each macro has:
  - Metal4 drawing (50/0): the picture, built from square pixels
  - Metal4 nofill (50/23) and TopMetal1 nofill (126/23): keep the shuttle's
    metal fill off the picture (both are on the TT CMOS5L layer allow-list)
  - prBoundary (189/4): the macro outline
and a LEF with CLASS BLOCK and one Metal4 OBS over the whole macro, so the
router keeps Metal4 wires out while Metal2/Metal3 may still pass underneath.

Usage:
  make_art.py IMAGE OUTDIR [--name pemu_art] [--pixel 1.0] [--panels 4]
              [--panel-w 36.0] [--panel-pitch 50.0] [--height 181.44]
              [--invert] [--no-nofill]
IMAGE may be any picture PIL reads; it is scaled to fit and thresholded.
Use IMAGE=demo for a built-in test picture.
"""
import argparse
import os

import gdstk
import numpy as np
from PIL import Image, ImageDraw, ImageFont

M4 = (50, 0)
M4_NOFILL = (50, 23)
TM1_NOFILL = (126, 23)
PRBOUND = (189, 4)
GRID = 0.005  # manufacturing grid, um
INSET = 1.0   # keep art this far inside the macro edge, um
MAX_SOLID = 30.0  # Slt.c: widest metal allowed without slits, um


def snap(v):
    return round(round(v / GRID) * GRID, 3)


def demo_image(w, h):
    img = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(img)
    d.rectangle([2, 2, w - 3, h - 3], outline=255, width=3)
    try:
        font = ImageFont.load_default(size=int(h * 0.28))
    except TypeError:
        font = ImageFont.load_default()
    # one letter per panel, so no letter is cut by a power stripe
    for i, ch in enumerate("PEMU"):
        d.text((17 + 50 * i, h // 3), ch, fill=255, font=font, anchor="mm")
    # a square wave under the text, like a logic trace
    y0, y1 = int(h * 0.62), int(h * 0.80)
    x, hi = 8, False
    while x < w - 8:
        nx = min(x + 16, w - 8)
        y = y0 if hi else y1
        d.line([(x, y), (nx, y)], fill=255, width=3)
        d.line([(nx, y0), (nx, y1)], fill=255, width=3)
        x, hi = nx, not hi
    return img


def load_bitmap(path, w_px, h_px, invert):
    img = demo_image(w_px, h_px) if path == "demo" else Image.open(path).convert("L")
    img.thumbnail((w_px, h_px), Image.LANCZOS)
    canvas = Image.new("L", (w_px, h_px), 0)
    canvas.paste(img, ((w_px - img.width) // 2, (h_px - img.height) // 2))
    bm = np.array(canvas) >= 128
    if invert:
        bm = ~bm
    return bm[::-1]  # row 0 = bottom (layout y grows upward)


def fix_diagonals(bm):
    """Pixels that touch only at a corner make a zero-width notch (fails
    Mn.b). Fill one of the two empty pixels to join them."""
    fixed, h, w = 0, *bm.shape
    while True:
        n = _fix_pass(bm, h, w)
        fixed += n
        if not n:
            return fixed


def _fix_pass(bm, h, w):
    fixed = 0
    for y in range(h - 1):
        for x in range(w - 1):
            a, b, c, d = bm[y, x], bm[y, x + 1], bm[y + 1, x], bm[y + 1, x + 1]
            if a and d and not b and not c:
                bm[y, x + 1] = True
                fixed += 1
            elif b and c and not a and not d:
                bm[y, x] = True
                fixed += 1
    return fixed


def panel_polygons(bm, pixel, x_off):
    """Merge pixel runs per row into rectangles, then merge the polygons."""
    rects = []
    h, w = bm.shape
    for y in range(h):
        x = 0
        while x < w:
            if bm[y, x]:
                x0 = x
                while x < w and bm[y, x]:
                    x += 1
                rects.append(gdstk.rectangle(
                    (snap(x_off + x0 * pixel), snap(INSET + y * pixel)),
                    (snap(x_off + x * pixel), snap(INSET + (y + 1) * pixel)),
                    layer=M4[0], datatype=M4[1]))
            else:
                x += 1
    return gdstk.boolean(rects, [], "or", layer=M4[0], datatype=M4[1]) if rects else []


def write_lef(path, name, w, h):
    with open(path, "w") as f:
        f.write(f"""VERSION 5.7 ;
BUSBITCHARS "[]" ;
DIVIDERCHAR "/" ;
MACRO {name}
  CLASS BLOCK ;
  FOREIGN {name} ;
  ORIGIN 0.000 0.000 ;
  SIZE {w:.3f} BY {h:.3f} ;
  OBS
    LAYER Metal4 ;
      RECT 0.000 0.000 {w:.3f} {h:.3f} ;
  END
END {name}
END LIBRARY
""")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("outdir")
    ap.add_argument("--name", default="pemu_art")
    ap.add_argument("--pixel", type=float, default=1.0)
    ap.add_argument("--panels", type=int, default=4)
    ap.add_argument("--panel-w", type=float, default=36.0)
    ap.add_argument("--panel-pitch", type=float, default=50.0)
    ap.add_argument("--height", type=float, default=181.44)
    ap.add_argument("--invert", action="store_true")
    ap.add_argument("--no-nofill", action="store_true")
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)

    # The picture spans all panels plus the stripe gaps between them; the
    # pixels that fall in a gap are dropped (the power stripes run there).
    art_w = a.panel_w - 2 * INSET
    art_h = a.height - 2 * INSET
    total_w = (a.panels - 1) * a.panel_pitch + art_w
    w_px, h_px = int(total_w / a.pixel), int(art_h / a.pixel)
    bm = load_bitmap(a.image, w_px, h_px, a.invert)
    print(f"bitmap {w_px}x{h_px} px at {a.pixel} um/px -> {total_w:.1f} x {art_h:.1f} um overall")

    names = []
    for p in range(a.panels):
        name = f"{a.name}_{p}"
        x_um = p * a.panel_pitch
        c0, c1 = int(round(x_um / a.pixel)), int(round((x_um + art_w) / a.pixel))
        sub = bm[:, c0:min(c1, w_px)].copy()
        nfix = fix_diagonals(sub)
        lib = gdstk.Library(unit=1e-6, precision=1e-9)
        cell = lib.new_cell(name)
        polys = panel_polygons(sub, a.pixel, INSET)
        cell.add(*polys)
        box = ((0, 0), (a.panel_w, a.height))
        cell.add(gdstk.rectangle(*box, layer=PRBOUND[0], datatype=PRBOUND[1]))
        if not a.no_nofill:
            for l, d in (M4_NOFILL, TM1_NOFILL):
                cell.add(gdstk.rectangle(*box, layer=l, datatype=d))
        lib.write_gds(os.path.join(a.outdir, f"{name}.gds"))
        write_lef(os.path.join(a.outdir, f"{name}.lef"), name, a.panel_w, a.height)
        area = sum(pp.area() for pp in polys)
        print(f"  {name}: {len(polys)} polygons, metal {area:.0f} um2 "
              f"({100 * area / (a.panel_w * a.height):.0f}% of panel), {nfix} diagonal joins")
        names.append(name)

    # preview PNG of the whole picture as it will be cut
    prev = np.zeros((h_px, w_px), np.uint8) + 40
    for p in range(a.panels):
        c0 = int(round(p * a.panel_pitch / a.pixel))
        c1 = min(int(round((p * a.panel_pitch + art_w) / a.pixel)), w_px)
        prev[:, c0:c1] = np.where(bm[:, c0:c1], 255, 0)
    Image.fromarray(prev[::-1]).resize((w_px * 3, h_px * 3), Image.NEAREST).save(
        os.path.join(a.outdir, f"{a.name}_preview.png"))
    print("cells:", " ".join(names))


if __name__ == "__main__":
    main()
