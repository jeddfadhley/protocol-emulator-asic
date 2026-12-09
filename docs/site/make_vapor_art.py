#!/usr/bin/env python3
"""Draw the site's vaporwave pixel scenes as tiny indexed PNGs: python3 docs/site/make_vapor_art.py

All original: a fluted Ionic column, a marble bust, a perspective checker floor and a striped
sun over a dithered sky, drawn from simple shapes (no source images). Written at 1 px per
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
FLOOR_LIGHT, FLOOR_DARK, HAZE = "#E9E7EC", "#2B2433", "#C9A0FF"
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
        self.bg = [[None] * w for _ in range(h)]   # sky and floor: faded at the edges
        self.mid = [[None] * w for _ in range(h)]  # sun: never faded
        self.fg = [[None] * w for _ in range(h)]   # column and bust: never faded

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

    def floor(self, vx):
        """Perspective checker floor; each pixel's light share is supersampled, so the far rows blur to haze."""
        hz = self.horizon
        for y in range(hz, self.h):
            for x in range(self.w):
                light = 0
                for sy in range(4):
                    dy = y - hz + (sy + .5) / 4
                    for sx in range(4):
                        u = math.floor((x + (sx + .5) / 4 - vx) / dy * 1.6)
                        light += (u + math.floor(24 / dy)) % 2
                light /= 16
                c = FLOOR_LIGHT if light > .7 else FLOOR_DARK if light < .3 else MARBLE[3]
                self.bg[y][x] = HAZE if dither(x, y, math.exp(-(y - hz + .5) / 1.6)) else c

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

    def bust(self, ox, oy, s=1.0):
        """Marble bust in profile (facing right) on a socle: a drawn outline, shaded as a rounded relief."""
        outline = [(12, 0), (16, .5), (19, 2), (21, 4.5), (21.5, 7), (22, 9), (22.3, 10), (24.6, 13.6), (22.5, 14.3),
                   (22.8, 15.2), (22, 16), (22.6, 16.8), (21.6, 17.8), (22, 19.5), (20, 21), (17.5, 21.5), (17.5, 23.5),
                   (20.5, 25.5), (22, 29), (14, 30.4), (5.5, 29.5), (3.5, 26), (7.5, 23), (9, 20), (6, 17.5), (4.5, 13),
                   (5, 8), (7, 3.5), (9.5, 1)]
        pts = [(x * s, y * s) for x, y in outline]

        def inside(x, y):
            hit = False
            for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
                if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
                    hit = not hit
            return hit
        W, H = int(25 * s) + 1, int(31 * s)
        mask = {(px, py) for py in range(H) for px in range(W) if inside(px + .5, py + .5)}
        R = 4 * s

        def height(px, py):
            if (px, py) not in mask:
                return 0.0
            d = min(R, min(math.hypot(px - qx, py - qy) for qx, qy in edge))
            z = R * math.sqrt(d / R)
            x, y = px / s, py / s
            if (y < 6 and x < 19.5) or (x < 13.5 and y < 18) or (y < 4.5):     # hair: tight curls
                row = round(y / 2.4)                                             # curls on a staggered grid
                cxl = round((x - row % 2 * 1.3) / 2.6) * 2.6 + row % 2 * 1.3
                dd = ((x - cxl) ** 2 + (y - row * 2.4) ** 2) / 1.6
                z += 1.1 * s * max(0, 1 - dd) - .4 * s
            if math.hypot(x - 11.5, y - 12.5) < 1.6:                            # ear
                z -= .8 * s
            if math.hypot(x - 19.6, (y - 10.2) * 1.5) < 1.4:                    # eye socket
                z -= 1.6 * s
            if 20.5 < x < 23 and 15.6 < y < 16.4:                               # lips
                z -= .6 * s
            if 4 < x < 17 and y > 23:                                           # drapery folds
                z += .7 * s * math.sin((x * .8 + y * 1.1) * 1.2)
            return z
        edge = [(px, py) for px, py in mask if any((px + dx, py + dy) not in mask
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))]
        L = (.6, -.55, .58)   # light from the upper right, the side the face looks to
        for px, py in mask:
            gx = height(px + 1, py) - height(px - 1, py)
            gy = height(px, py + 1) - height(px, py - 1)
            n = (-gx / 2, -gy / 2, 1)
            lit = max(0, sum(a * b for a, b in zip(n, L)) / math.sqrt(sum(c * c for c in n)))
            self.put(ox + px, oy + py, tone(.1 + 1.0 * lit, ox + px, oy + py))
        # Socle and plinth.
        cx = ox + int(13 * s)
        for dy, w, lvl in ((0, 3, .6), (1, 4, .8), (2, 7, .95), (3, 7, .6), (4, 7, .6), (5, 7, .5)):
            y = oy + H + dy
            for x in range(cx - int(w * s), cx + int(w * s)):
                self.put(x, y, tone(lvl - .45 * max(0, (cx - x) / (w * s)), x, y))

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
    # Wide header scene: column, sun and floor (Reference, Power).
    s = Scene(84, 40, 28)
    s.sky(12); s.sun(54, 20, 12); s.floor(52); s.column(18, 2, 39, 10)
    s.save("temple.png")
    # Wide header scene: bust before the sun (manual pages).
    s = Scene(84, 40, 28)
    s.sky(12); s.sun(30, 20, 12); s.floor(42); s.bust(50, 1)
    s.save("bust-wide.png")
    # Tall margin scene: bust (Verification).
    s = Scene(56, 76, 52)
    s.sky(12); s.sun(30, 34, 15); s.floor(28); s.bust(12, 14, 1.2)
    s.save("bust-tall.png")
    # Tall margin scene: column (Results).
    s = Scene(56, 76, 52)
    s.sky(12); s.sun(34, 38, 14); s.floor(26); s.column(20, 10, 70, 10)
    s.save("column-tall.png")
    button_strip()


if __name__ == "__main__":
    main()
