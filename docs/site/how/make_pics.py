#!/usr/bin/env python3
"""The pictures of the Why page's bending-picture figure: 128 by 96 one-bit drawings, written into the ART line of ../play.js.
    python3 make_pics.py [--check]"""
import re
import sys
from pathlib import Path
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
W, H = 128, 96


def new():
    im = Image.new("1", (W, H), 0)
    return im, ImageDraw.Draw(im)


def city():
    im, d = new()
    d.ellipse((12, 6, 34, 28), fill=1)
    d.ellipse((20, 2, 41, 23), fill=0)                                        # moon
    for x, y in ((52, 8), (66, 18), (94, 6), (118, 14), (45, 25), (6, 40), (104, 24), (60, 33)):
        d.point((x, y), 1)
    d.line((112, 30, 112, 34), fill=1)
    d.line((110, 32, 114, 32), fill=1)

    def tower(x, y, w, lit, sx=5, sy=6):
        d.rectangle((x, y, x + w - 1, 93), outline=1, fill=0)
        k, bits = 0, bin(lit)[2:]
        for yy in range(y + 4, 88, sy):
            for xx in range(x + 3, x + w - 4, sx):
                if bits[k % len(bits)] == "1":
                    d.rectangle((xx, yy, xx + 2, yy + 2), fill=1)
                k += 1
    tower(3, 52, 24, 0b1101101011)
    tower(29, 35, 19, 0b10110111)
    tower(50, 60, 19, 0b11101101)
    tower(71, 24, 24, 0b1011101101)
    tower(97, 46, 27, 0b110111011)
    d.polygon([(29, 34), (38, 26), (47, 34)], outline=1, fill=0)
    d.line((82, 9, 82, 24), fill=1)
    d.line((79, 15, 85, 15), fill=1)
    d.line((80, 19, 84, 19), fill=1)
    d.rectangle((102, 41, 108, 46), outline=1, fill=0)
    d.rectangle((0, 94, 127, 95), fill=1)
    return im


def ship():
    im, d = new()
    d.polygon([(61, 12), (61, 66), (20, 66)], fill=1)
    d.polygon([(75, 18), (75, 66), (108, 66)], fill=1)
    for y in (28, 42, 55):
        d.line((16, y, 112, y), fill=0)
    d.rectangle((67, 5, 69, 72), fill=1)
    d.polygon([(70, 4), (87, 8), (70, 12)], fill=1)
    d.polygon([(11, 72), (117, 72), (101, 87), (26, 87)], fill=1)
    for x in (36, 50, 64, 78, 92):
        d.ellipse((x, 76, x + 4, 80), fill=0)
    for x in range(W):
        y = 91 + (0, 1, 2, 2, 1, 0, 0, 0)[x // 2 % 8]
        d.rectangle((x, y, x, y + 1), fill=1)
    d.ellipse((6, 6, 22, 22), fill=1)
    for gx, gy in ((100, 14), (112, 24)):                                     # two gulls
        d.line([(gx - 5, gy - 2), (gx - 2, gy - 4), (gx, gy), (gx + 2, gy - 4), (gx + 5, gy - 2)], fill=1)
    return im


def chronium():
    """The site's own mark (brand/mark.svg, 32 by 32): the letters and the frame at twice the size, over the name in 5 by 7 letters."""
    im, d = new()
    svg = (HERE.parent / "brand/mark.svg").read_text()
    for x, y, w, h, col in re.findall(r'<rect x="(\d+)" y="(\d+)" width="(\d+)" height="(\d+)" fill="(#\w+)"', svg):
        if col in ("#000000", "#550055"):
            continue
        x, y, w, h = map(int, (x, y, w, h))
        d.rectangle((34 + 2 * x, 4 + 2 * y, 34 + 2 * (x + w) - 1, 4 + 2 * (y + h) - 1), fill=1)
    glyph = {"C": "01110 10001 10000 10000 10000 10001 01110", "H": "10001 10001 10001 11111 10001 10001 10001", "R": "11110 10001 10001 11110 10100 10010 10001",
             "O": "01110 10001 10001 10001 10001 10001 01110", "N": "10001 11001 10101 10011 10001 10001 10001", "I": "11111 00100 00100 00100 00100 00100 11111",
             "U": "10001 10001 10001 10001 10001 10001 01110", "M": "10001 11011 10101 10101 10001 10001 10001"}
    word = "CHRONIUM"
    x0 = (W - (len(word) * 14 - 4)) // 2
    for k, ch in enumerate(word):
        for r, bits in enumerate(glyph[ch].split()):
            for c, b in enumerate(bits):
                if b == "1":
                    d.rectangle((x0 + 14 * k + 2 * c, 76 + 2 * r, x0 + 14 * k + 2 * c + 1, 77 + 2 * r), fill=1)
    return im


def pack(im):
    return "".join(f"{int(''.join('1' if im.getpixel((x + i, y)) else '0' for i in range(4)), 2):x}" for y in range(H) for x in range(0, W, 4))


if __name__ == "__main__":
    art = {"city": city(), "ship": ship(), "chronium": chronium()}
    line = "const ART = {" + ", ".join(f'"{k}": "{pack(v)}"' for k, v in art.items()) + "};"
    js = HERE.parent / "play.js"
    text = js.read_text()
    out, n = re.subn(r"^const ART = \{.*\};$", lambda m: line, text, count=1, flags=re.M)
    assert n == 1
    if "--check" in sys.argv:
        print("ART matches make_pics.py" if out == text else "ART is stale: run make_pics.py")
        sys.exit(out != text)
    js.write_text(out)
    print({k: max(sum(1 for x in range(W) if v.getpixel((x, y))) for y in range(H)) for k, v in art.items()})
