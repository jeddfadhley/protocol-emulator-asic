"""Minimal SVG writer for the write-up figures in docs/figures/.

Static SVG with real text, so the figures render on GitHub as plain
images. White background, black and grey lines, one accent colour.
Output is deterministic: the same inputs give byte-identical files.
"""
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "figures"

FONT = "Helvetica, Arial, sans-serif"
INK = "#1A1A1A"      # lines and text
GREY = "#6B6B6B"     # secondary text
RULE = "#BDBDBD"     # light rules and grid
FILL = "#F2F2F2"     # light box fill
ACCENT = "#B4315C"   # the one accent colour
ACCENT_FILL = "#F6E3EA"
MARK = {INK: "ah", GREY: "ahg", ACCENT: "aha"}


class Svg:
    def __init__(self, w, h, title, desc):
        self.w, self.h, self.title_s, self.desc = w, h, title, desc
        self.o = []

    # primitives -----------------------------------------------------------
    def rect(self, x, y, w, h, fill="#FFFFFF", stroke=INK, sw=1.5, r=4, dash=None):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.o.append(f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="{r:g}" '
                      f'fill="{fill}" stroke="{stroke}" stroke-width="{sw:g}"{d}/>')

    def line(self, x1, y1, x2, y2, stroke=INK, sw=1.5, dash=None, arrow=False):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        m = f' marker-end="url(#{MARK[stroke]})"' if arrow else ""
        self.o.append(f'<line x1="{x1:g}" y1="{y1:g}" x2="{x2:g}" y2="{y2:g}" stroke="{stroke}" '
                      f'stroke-width="{sw:g}"{d}{m}/>')

    def path(self, d, stroke=INK, sw=1.5, fill="none", dash=None, arrow=False):
        da = f' stroke-dasharray="{dash}"' if dash else ""
        m = f' marker-end="url(#{MARK[stroke]})"' if arrow else ""
        self.o.append(f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{sw:g}" '
                      f'stroke-linejoin="round"{da}{m}/>')

    def poly(self, pts, stroke=INK, sw=2, fill="none"):
        p = " ".join(f"{x:g},{y:g}" for x, y in pts)
        self.o.append(f'<polyline points="{p}" fill="{fill}" stroke="{stroke}" stroke-width="{sw:g}" '
                      f'stroke-linejoin="miter"/>')

    def text(self, x, y, s, size=14, color=INK, anchor="start", bold=False, italic=False, mono=False):
        a = f' text-anchor="{anchor}"' if anchor != "start" else ""
        b = ' font-weight="700"' if bold else ""
        i = ' font-style="italic"' if italic else ""
        f = ' font-family="Menlo, Consolas, monospace"' if mono else ""
        self.o.append(f'<text x="{x:g}" y="{y:g}" font-size="{size:g}" fill="{color}"{a}{b}{i}{f}>'
                      f'{escape(s)}</text>')

    def arrow(self, x1, y1, x2, y2, stroke=INK, sw=1.5, dash=None):
        self.line(x1, y1, x2, y2, stroke, sw, dash, arrow=True)

    # composites -----------------------------------------------------------
    def box(self, x, y, w, h, lines, fill="#FFFFFF", stroke=INK, size=14, dash=None, bold_first=True,
            color=INK):
        """A box with centred lines of text; the first line bold."""
        self.rect(x, y, w, h, fill, stroke, dash=dash)
        n = len(lines)
        lh = size + 5
        top = y + h / 2 - (n - 1) * lh / 2 + size * 0.36
        for k, s in enumerate(lines):
            self.text(x + w / 2, top + k * lh, s, size if k == 0 else size - 1,
                      color if k == 0 else (color if color != INK else GREY), "middle",
                      bold=bold_first and k == 0)

    def save(self, name):
        markers = "".join(
            f'<marker id="{m}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
            f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>'
            for c, m in MARK.items())
        head = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" '
                f'width="{self.w}" height="{self.h}" font-family="{FONT}" role="img">\n'
                f'<title>{escape(self.title_s)}</title>\n<desc>{escape(self.desc)}</desc>\n'
                f'<defs>{markers}</defs>\n'
                f'<rect width="{self.w}" height="{self.h}" fill="#FFFFFF"/>\n')
        body = "\n".join(self.o)
        path = OUT / name
        path.write_text(head + body + "\n</svg>\n")
        print("wrote", path.relative_to(ROOT))
        return path
