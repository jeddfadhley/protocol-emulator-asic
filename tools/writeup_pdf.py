"""Print the write-up page of a built site to a PDF with headless Chrome.

    python3 docs/site/build_site.py site && python3 tools/writeup_pdf.py site [--max-pages 20]

Writes site/writeup.pdf from site/writeup.html (docs/writeup.md rendered with the site's styles; the print
rules are the @media print blocks in docs/site/report.css: a white page with light drawings). Folded tables are printed
open. The site's drawings are dark, so each SVG the page shows is printed from a light copy (light() below): the same
drawing with every colour's lightness flipped, written beside the original and removed after printing. The opening
figure has a hand-made light drawing (figures/wu-claim.svg). The wide drawings are printed, not the phone ones.
Fails if Chrome is missing, the PDF is empty or it has more pages than --max-pages.
"""
import argparse
import colorsys
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CHROMES = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
           "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]


def chrome():
    for c in [os.environ.get("CHROME", "")] + CHROMES:
        if c and (shutil.which(c) or Path(c).is_file()):
            return shutil.which(c) or c
    sys.exit("writeup_pdf: no Chrome or Chromium found (set CHROME)")


DARK_CARD = 0.106   # lightness of the site's card colour (#1C1920), which becomes white


def light(svg):
    """The same drawing for a white page: each hex colour keeps its hue and saturation and gets the opposite lightness,
    scaled so the dark card colour lands on white."""
    def flip(m):
        h = m[1] if len(m[1]) == 6 else "".join(c * 2 for c in m[1])
        hue, lum, sat = colorsys.rgb_to_hls(*(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)))
        r, g, b = colorsys.hls_to_rgb(hue, min(1.0, (1 - lum) / (1 - DARK_CARD)), sat)
        return "#%02X%02X%02X" % (round(r * 255), round(g * 255), round(b * 255))
    return re.sub(r"#([0-9A-Fa-f]{6}|[0-9A-Fa-f]{3})\b", flip, svg)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("site", help="a directory built by docs/site/build_site.py")
    ap.add_argument("--out", help="PDF path (default SITE/writeup.pdf)")
    ap.add_argument("--max-pages", type=int, default=20)
    a = ap.parse_args()
    site = Path(a.site).resolve()
    out = Path(a.out).resolve() if a.out else site / "writeup.pdf"
    page = (site / "writeup.html").read_text()
    page = page.replace("<details", "<details open")                 # print folded tables and notes open
    # Print the record tables as tables: the phone cards (table.stack) would run over several pages at A4 width.
    page = re.sub(r'<table class="stack ', '<table class="', page)
    page = re.sub(r"<video\b[^>]*\bposter=\"([^\"]+)\"[^>]*>.*?</video>", r'<img src="\1" alt="">', page, flags=re.S)
    # Print the wide drawings (an A4 page is narrower than the site's phone breakpoint) on white.
    page = re.sub(r'<source media="\(max-width:\d+px\)"[^>]*>', "", page)
    page = page.replace("figures/wu-claim-dark.svg", "figures/wu-claim.svg")
    made = []
    def lit(m):
        src = site / m[1]
        if not src.is_file() or m[1].endswith("wu-claim.svg"):
            return m[0]
        copy = src.with_name("print-" + src.name)
        copy.write_text(light(src.read_text()))
        made.append(copy)
        return f'src="{copy.relative_to(site).as_posix()}"'
    page = re.sub(r'src="(figures/[^"]+\.svg)"', lit, page)
    tmp = site / "writeup-print.html"
    tmp.write_text(page)
    try:
        with tempfile.TemporaryDirectory() as profile:
            subprocess.run([chrome(), "--headless=new", "--disable-gpu", "--no-sandbox", f"--user-data-dir={profile}",
                            "--no-pdf-header-footer", "--virtual-time-budget=8000", f"--print-to-pdf={out}",
                            tmp.as_uri()], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=300)
    finally:
        tmp.unlink(missing_ok=True)
        for copy in made:
            copy.unlink(missing_ok=True)
    data = out.read_bytes() if out.is_file() else b""
    pages = len(re.findall(rb"/Type\s*/Page[^s]", data))
    print(f"{out}: {pages} pages, {len(data) // 1024} KB")
    if not pages:
        sys.exit("writeup_pdf: empty PDF")
    if pages > a.max_pages:
        sys.exit(f"writeup_pdf: {pages} pages is more than {a.max_pages}")


if __name__ == "__main__":
    main()
