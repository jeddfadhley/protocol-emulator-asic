"""Label the routed chip picture: docs/figures/layout.jpg.

Each label sits at the centre of the cells it names, taken from the final
placement (DEF) and the routed netlist, so it can be redrawn for any layout.
All inputs come from a GDS run's artifacts:

    python3 docs/figures/label_layout.py <gds_render.png> <final/def/*.def> \
        <final/nl/*.nl.v> docs/figures/layout.jpg

gds_render.png is the gds_render artifact (the whole die, 10 px per um).
"""
import re
import sys
from collections import defaultdict

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image

Image.MAX_IMAGE_PIXELS = None

MEMORIES = {   # netlist prefix of a latch's Q net -> label
    "u_core.u_imem0": "engine 0 program memory\n1,024 latches",
    "u_core.u_imem1": "engine 1 program memory\n1,024 latches",
    "u_core.u_pram": "packet RAM\n2,048 latches",
}
NOT_LOGIC = ("fill", "decap", "tap", "antenna", "dlhrq", "pemu_art")


def main(png, def_path, nl_path, out):
    # which memory each latch belongs to, by the net its Q pin drives
    owner = {}
    nl = open(nl_path).read()
    for m in re.finditer(r"sg13cmos5l_dlhrq_1 (\S+) \(.*?\.Q\(\\?(\S+?)\.word\[", nl, re.S):
        owner[m.group(1)] = m.group(2)

    d = open(def_path).read()
    (w, h), = [(int(a), int(b)) for a, b in
               re.findall(r"DIEAREA \( 0 0 \) \( (\d+) (\d+) \)", d)]
    pts = defaultdict(list)
    for name, cell, x, y in re.findall(
            r"^\s*- (\S+) (\S+) \+ (?:PLACED|FIXED) \( (\d+) (\d+) \)", d, re.M):
        if name in owner:
            pts[owner[name]].append((int(x), int(y)))
        elif cell.startswith("pemu_art"):
            pts["art"].append((int(x), int(y)))
        elif not any(k in cell for k in NOT_LOGIC):
            pts["logic"].append((int(x), int(y)))

    img = Image.open(png).convert("RGB")
    scale = img.width / w
    small = img.resize((1600, round(1600 * img.height / img.width)), Image.LANCZOS)
    k = small.width / img.width * scale     # DEF units -> small-image pixels

    def centre(key):
        p = pts[key]
        return (sum(x for x, _ in p) / len(p) * k,
                small.height - sum(y for _, y in p) / len(p) * k)

    fig = plt.figure(figsize=(small.width / 100, small.height / 100), dpi=100)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.imshow(small)
    ax.axis("off")
    box = dict(boxstyle="square,pad=0.35", fc="#F3F5F4", ec="#17191C", lw=1, alpha=0.95)  # Ink & Paper
    for key, text in MEMORIES.items():
        ax.text(*centre(key), text, ha="center", va="center", fontsize=13, bbox=box)
    lx, ly = centre("logic")
    ax.text(lx, ly, "engines, FIFOs, SPI, DMA, pins\n(standard logic)",
            ha="center", va="center", fontsize=13, bbox=box)
    if pts["art"]:
        # the art macros' origins are their lower-left corners: label below them
        ax_, ay = centre("art")
        ax.text(ax_ + 45, ay + 40, "chip art: the PEMU emu",
                ha="center", va="top", fontsize=13, bbox=box)
    ax.text(6, 6, f"{w / 1e6:.2f} mm x {h / 1e6:.2f} mm (8x4 tiles)",
            ha="left", va="top", fontsize=13, bbox=box)
    fig.savefig(out, dpi=100, pil_kwargs={"quality": 88})
    for key in list(MEMORIES) + ["logic", "art"]:
        print(key, len(pts[key]), "cells")


if __name__ == "__main__":
    main(*sys.argv[1:5])
