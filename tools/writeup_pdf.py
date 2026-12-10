"""Print the write-up page of a built site to a PDF with headless Chrome.

    python3 docs/site/build_site.py site && python3 tools/writeup_pdf.py site [--max-pages 20]

Writes site/writeup.pdf from site/writeup.html (docs/writeup.md rendered with the site's styles; the print
rules are the @media print blocks in docs/site/report.css: a white page, the drawings on dark plates). Folded tables are printed open. Fails if Chrome
is missing, the PDF is empty or it has more pages than --max-pages.
"""
import argparse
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
    tmp = site / "writeup-print.html"
    tmp.write_text(page)
    try:
        with tempfile.TemporaryDirectory() as profile:
            subprocess.run([chrome(), "--headless=new", "--disable-gpu", "--no-sandbox", f"--user-data-dir={profile}",
                            "--no-pdf-header-footer", "--virtual-time-budget=8000", f"--print-to-pdf={out}",
                            tmp.as_uri()], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=300)
    finally:
        tmp.unlink(missing_ok=True)
    data = out.read_bytes() if out.is_file() else b""
    pages = len(re.findall(rb"/Type\s*/Page[^s]", data))
    print(f"{out}: {pages} pages, {len(data) // 1024} KB")
    if not pages:
        sys.exit("writeup_pdf: empty PDF")
    if pages > a.max_pages:
        sys.exit(f"writeup_pdf: {pages} pages is more than {a.max_pages}")


if __name__ == "__main__":
    main()
