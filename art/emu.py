"""Draw the PEMU emu: 184 x 179 um art, 4 strips (x 0-34, 50-84, 100-134,
150-184) with power stripes in the gaps, drawn as a fence."""
import sys
from PIL import Image, ImageDraw, ImageFont
S = 4
W, H = 184, 179
img = Image.new("L", (W * S, H * S), 0)
d = ImageDraw.Draw(img)
def P(*pts): return [(x * S, y * S) for x, y in pts]
def L(pts, w, f=255): d.line(P(*pts), fill=f, width=int(w * S), joint="curve")
def E(cx, cy, rx, ry, f=255): d.ellipse(P((cx - rx, cy - ry), (cx + rx, cy + ry)), fill=f)

GROUND = 140
# body: a big shaggy oval, tail end drooping to the left
E(80, 84, 42, 25)
for i in range(11):                      # shaggy fringe along the bottom
    x = 44 + i * 7
    d.polygon(P((x - 4, 96), (x + 4, 96), (x - 1 + (i % 2), 112 - abs(i - 5))), fill=255)
d.polygon(P((44, 72), (26, 94), (32, 100), (46, 98)), fill=255)   # tail droop
# neck: curves up from the chest to the head
d.polygon(P((104, 74), (122, 76), (118, 50), (116, 22), (110, 22), (110, 50)), fill=255)
# head and beak
E(116, 18, 8, 6)
d.polygon(P((121, 14), (133, 19), (121, 22)), fill=255)
E(117, 16, 1.6, 1.6, 0)                  # eye
# legs: long shanks, three toes each
for hip, knee, foot in (((64, 102), (68, 120), (62, GROUND)), ((76, 102), (81, 120), (76, GROUND))):
    L([hip, knee, foot], 4.5)
    for dx in (-6, 2, 9):
        L([foot, (foot[0] + dx, GROUND + 2)], 2.2)
# feather texture: small chevrons cut into the body (also keeps metal < 30 um wide)
for row, y in enumerate(range(66, 102, 7)):
    for x in range(46 + (row % 2) * 4, 120, 8):
        if (x - 80) ** 2 / 40 ** 2 + (y - 84) ** 2 / 23 ** 2 < 0.85:
            L([(x - 2.2, y - 1.5), (x, y + 1.2), (x + 2.2, y - 1.5)], 1.3, 0)
# a sun in the first strip
E(17, 22, 9, 9)
for k in range(8):
    import math
    t = k * math.pi / 4
    L([(17 + 12 * math.cos(t), 22 + 12 * math.sin(t)), (17 + 15.5 * math.cos(t), 22 + 15.5 * math.sin(t))], 2)
# ground line, and an emu egg in the last strip
L([(2, GROUND + 3), (W - 2, GROUND + 3)], 2)
E(167, GROUND - 7, 7, 9)
E(165, GROUND - 10, 2, 3, 0)            # shine
# PEMU, one letter per strip so no letter crosses a stripe
try:
    font = ImageFont.load_default(size=30 * S)
except TypeError:
    font = ImageFont.load_default()
for i, ch in enumerate("PEMU"):
    d.text(((17 + 50 * i) * S, 162 * S), ch, fill=255, font=font, anchor="mm")
img.save(sys.argv[1])
