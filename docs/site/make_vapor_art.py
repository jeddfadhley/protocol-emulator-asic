#!/usr/bin/env python3
"""Draw the site's vaporwave pixel scenes as tiny indexed PNGs: python3 docs/site/make_vapor_art.py

All original: a fluted Ionic column and a striped sun over a horizon glow, and a headless winged
statue on a ship's prow, drawn from simple shapes (no source images). Written at 1 px per
pixel; the site scales them by a whole number with image-rendering: pixelated (vapor.css).
Output: docs/site/vapor/*.png. Needs Pillow.
"""
import math
from pathlib import Path

from PIL import Image

OUT = Path(__file__).resolve().parent / "vapor"

# Palette. Marble tones light to dark; sun and sky from the site palette plus sunset orange and warm yellow.
MARBLE = ["#FFFFFF", "#E4DEEA", "#BFB6CA", "#8F86A0", "#5E5670"]
SUN = ["#FFE45C", "#FFC04A", "#FF9A3C"]
SKY = ["#55E0F0", "#9FA8F0", "#C9A0FF", "#FF7AC8", "#FF66B8"]
# Statue: cream marble with lavender and pink in the shadows, light to dark.
STATUE = ["#FFFBF2", "#F6E6EC", "#E9C6E0", "#C7A6DC", "#9580BE", "#6A5A92"]
BAYER = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]


def dither(x, y, f):
    """True with probability f, as a 4x4 ordered pattern."""
    return f > (BAYER[y % 4][x % 4] + 0.5) / 16


def ramp(stops, f, x, y):
    """Colour at position f (0..1) along stops, dithered between neighbouring stops."""
    f = min(max(f, 0), 1) * (len(stops) - 1)
    i = min(int(f), len(stops) - 2)
    return stops[i + 1] if dither(x, y, f - i) else stops[i]


def tone(level, x, y):
    """Marble tone for brightness 0..1 (1 = lightest), dithered."""
    return ramp(MARBLE[::-1], level, x, y)


class Scene:
    def __init__(self, w, h, horizon):
        self.w, self.h, self.horizon = w, h, horizon
        self.bg = [[None] * w for _ in range(h)]   # horizon glow: faded at the edges
        self.mid = [[None] * w for _ in range(h)]  # sun: never faded
        self.fg = [[None] * w for _ in range(h)]   # column and statue: never faded

    def sky(self, glow):
        """A glow above the horizon only, dithered out into the page's dark background (no sky box)."""
        for y in range(self.horizon - glow, self.horizon):
            f = (y - self.horizon + glow + .5) / glow
            for x in range(self.w):
                if dither(x, y, min(1, f * 1.6)):
                    self.bg[y][x] = ramp(SKY, f, x, y)

    def sun(self, cx, cy, r):
        for y in range(cy - r, min(cy + r, self.horizon)):
            for x in range(cx - r, cx + r + 1):
                if (x - cx + .5) ** 2 + (y - cy + .5) ** 2 > r * r:
                    continue
                d = y - cy  # stripes in the lower half, thicker toward the horizon
                if d > 0:
                    step = max(3, r // 3)
                    k = d % step
                    if k < 1 + d * 2 // r:
                        continue
                self.mid[y][x] = ramp(SUN, (y - cy + r) / (2 * r), x, y)

    def column(self, cx, top, bottom, sw):
        """Ionic column centred at cx: volute capital, fluted shaft, base and plinth."""
        put = self.put
        half = sw // 2
        # Abacus (thin slab), volutes under its ends, echinus band.
        for x in range(cx - half - 4, cx + half + 4):
            put(x, top, tone(.9 if x < cx else .7, x, top))
            put(x, top + 1, tone(.55, x, top + 1))
        for vx in (cx - half - 2, cx + half + 1):
            for y in range(top + 2, top + 7):
                for x in range(vx - 2, vx + 3):
                    dd = (x - vx) ** 2 + (y - top - 4) ** 2
                    if dd <= 5:
                        put(x, y, tone(.85 if dd in (4, 5) and x <= vx else (.25 if dd == 0 else .6), x, y))
        for x in range(cx - half - 1, cx + half + 1):
            for y in (top + 2, top + 3):
                put(x, y, tone(.9 if (x + y) % 3 else .45, x, y))
        # Fluted shaft: cylinder shading, a groove every third pixel.
        for y in range(top + 4, bottom - 4):
            for x in range(cx - half, cx + half):
                nx = (x + .5 - cx) / half
                light = .95 - .75 * max(0, nx + .25) - .2 * nx * nx
                if (x - cx + half) % 3 == 1 and abs(nx) < .9:
                    light -= .3
                put(x, y, tone(light, x, y))
        # Base: torus, scotia, torus, plinth.
        for y, grow, lvl in ((bottom - 4, 1, .8), (bottom - 3, 0, .45), (bottom - 2, 2, .85), (bottom - 1, 3, .7)):
            w = half + grow
            for x in range(cx - w, cx + w):
                put(x, y, tone(lvl - .5 * max(0, (x - cx) / w), x, y))

    def statue(self, ox, oy):
        """Headless winged figure in wind-blown drapery on a ship's-prow plinth, after the Hellenistic
        Victory of Samothrace (public domain). Each part is a drawn outline shaded as a rounded relief,
        back to front: wing, plinth, figure. Facing right, one wing swept back."""
        wing = [(34, 30), (30, 22), (24, 14), (16, 7), (8, 2), (2, 1), (3, 5), (6, 12), (5, 18), (9, 20), (7, 26),
                (12, 28), (10, 34), (15, 36), (14, 42), (19, 44), (18, 50), (24, 50), (28, 46), (32, 40)]
        prow = [(10, 105), (48, 103), (63, 93), (61, 100), (57, 111), (51, 121), (45, 128), (10, 128)]
        base = [(8, 128), (56, 128), (56, 135), (8, 135)]
        body = [(37, 27), (41, 27), (45, 31), (47, 37), (45, 42), (46, 50), (49, 60), (53, 78), (51, 92), (56, 103),
                (46, 103), (46, 92), (45, 80), (40, 70), (35, 82), (32, 92), (31, 103), (24, 103), (26, 90), (29, 80),
                (32, 64), (31, 54), (32, 42), (34, 31)]
        cloth = [(33, 50), (22, 53), (11, 56), (16, 61), (9, 69), (15, 75), (11, 86), (22, 90), (30, 80), (34, 66)]

        def wing_tex(x, y):
            a = math.atan2(y - 36, x - 32)
            d = math.hypot(x - 32, y - 36)
            if d < 16:                                                   # rows of small covert feathers, scalloped
                return -1.1 if math.sin((d + .9 * math.sin(a * 22)) * 1.3) > .8 else 0
            return -1.2 if math.sin(a * 48) > .7 else 0                 # long flight feathers, thin gaps between

        def body_tex(x, y):
            phase = x * .95 - y * .36 + 1.6 * math.sin(y * .13)       # folds swept back by the wind
            if x > 43 and y > 60:                                        # cloth clings to the forward leg
                return -.8 if math.sin(phase * .7) > .9 else 0
            return -1.0 if math.sin(phase) > .78 else 0

        def prow_tex(x, y):
            return -.9 if (y - 104) % 7 == 6 else 0                      # plank seams

        for outline, tex, R in ((wing, wing_tex, 4), (cloth, body_tex, 3), (prow, prow_tex, 3), (base, lambda x, y: 0, 2),
                                (body, body_tex, 4)):
            self.relief(ox, oy, outline, tex, R)

    def relief(self, ox, oy, outline, tex, R):
        """Fill an outline, giving it a rounded height from its edge plus a texture, lit from the upper right."""
        xs, ys = [p[0] for p in outline], [p[1] for p in outline]

        def inside(x, y):
            hit = False
            for (x1, y1), (x2, y2) in zip(outline, outline[1:] + outline[:1]):
                if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
                    hit = not hit
            return hit
        mask = {(x, y) for y in range(min(ys), max(ys) + 1) for x in range(min(xs), max(xs) + 1) if inside(x + .5, y + .5)}
        edge = [(x, y) for x, y in mask if any((x + dx, y + dy) not in mask for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))]
        z = {}
        for x, y in mask:
            d = min(R, min(math.hypot(x - qx, y - qy) for qx, qy in edge) + .5)
            z[x, y] = R * math.sqrt(d / R) + tex(x + .5, y + .5)
        L = (.5, -.55, .67)
        # Where this part overlaps one drawn earlier, a dark edge keeps the two apart.
        seam = {(x, y) for x, y in edge if any((x + dx, y + dy) not in mask and self.fg_at(ox + x + dx, oy + y + dy)
                                               for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))}
        for x, y in mask:
            if (x, y) in seam:
                self.put(ox + x, oy + y, STATUE[4])
                continue
            gx = z.get((x + 1, y), 0) - z.get((x - 1, y), 0)
            gy = z.get((x, y + 1), 0) - z.get((x, y - 1), 0)
            n = (-gx / 2, -gy / 2, 1)
            lit = max(0, sum(a * b for a, b in zip(n, L)) / math.sqrt(sum(c * c for c in n)))
            self.put(ox + x, oy + y, ramp(STATUE, (.8 - lit) * 1.6, ox + x, oy + y))

    def fg_at(self, x, y):
        return 0 <= x < self.w and 0 <= y < self.h and self.fg[y][x] is not None

    def put(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            self.fg[y][x] = c

    def save(self, name, fade_side=12, fade_bottom=5):
        img = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        for y in range(self.h):
            for x in range(self.w):
                c = self.fg[y][x] or self.mid[y][x]
                if c is None:
                    a = min(1, (x + .5) / fade_side, (self.w - x - .5) / fade_side, (self.h - y - .5) / fade_bottom)
                    c = self.bg[y][x] if dither(x, y, a) else None
                if c:
                    img.putpixel((x, y), tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) + (255,))
        p = img.convert("RGB").quantize(colors=32, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
        # Index 0 is transparent: rebuild the palette image with a reserved transparent slot.
        pal = p.getpalette()[:3 * 32]
        out = Image.new("P", img.size, 0)
        out.putpalette([16, 13, 18] + pal)
        alpha = img.getchannel("A")
        out.putdata([0 if alpha.getpixel((i % self.w, i // self.w)) == 0 else v + 1 for i, v in enumerate(p.getdata())])
        out.save(OUT / name, optimize=True, transparency=0)


def button_strip():
    """Title-bar buttons (minimise, maximise, close): 16 x 14 px each, bevelled grey, drawn on a pixel grid."""
    d = {"#C0C0C0": [], "#FFFFFF": [], "#000000": [], "#808080": [], "#0A0A0A": []}
    for ox, glyph in ((0, "min"), (16, "max"), (34, "close")):
        d["#C0C0C0"].append(f"M{ox} 0h16v14h-16z")
        d["#FFFFFF"].append(f"M{ox} 0h15v1h-14v12h-1z")
        d["#000000"].append(f"M{ox} 13h16v1h-16zM{ox + 15} 0h1v14h-1z")
        d["#808080"].append(f"M{ox + 1} 12h14v1h-14zM{ox + 14} 1h1v12h-1z")
        g = d["#0A0A0A"]
        if glyph == "min":
            g.append(f"M{ox + 4} 9h6v2h-6z")
        elif glyph == "max":
            g.append(f"M{ox + 3} 2h9v2h-9zM{ox + 3} 4h1v7h-1zM{ox + 11} 4h1v7h-1zM{ox + 3} 10h9v1h-9z")
        else:
            for y, runs in enumerate([(0, 6), (1, 5), (2,), (3,), (2,), (1, 5), (0, 6)]):
                if len(runs) == 1:
                    g.append(f"M{ox + 4 + runs[0]} {y + 3}h{8 - 2 * runs[0]}v1h-{8 - 2 * runs[0]}z")
                else:
                    for x in runs:
                        g.append(f"M{ox + 4 + x} {y + 3}h2v1h-2z")
    paths = "".join(f'<path fill="{c}" d="{"".join(v)}"/>' for c, v in d.items())
    (OUT / "buttons.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" width="50" height="14" viewBox="0 0 50 14" '
                                     f'shape-rendering="crispEdges">{paths}</svg>\n')


def main():
    OUT.mkdir(exist_ok=True)
    for old in OUT.glob("*.png"):
        old.unlink()
    # Header scene for Reference: column and sun over a horizon glow.
    s = Scene(84, 36, 34)
    s.sky(12); s.sun(54, 20, 12); s.column(18, 2, 36, 10)
    s.save("temple.png")
    # Margin figure for Verification and Results: the winged statue alone.
    s = Scene(64, 136, 0)
    s.statue(0, 0)
    s.save("statue.png")
    button_strip()


if __name__ == "__main__":
    main()
