"""WCAG 2 contrast for every text/background token pair in report.css: python3 docs/site/check_contrast.py

Exits 1 if a pair is below AA (4.5:1 normal text, 3:1 large text and graphics)."""
import re
import sys
from pathlib import Path

CSS = (Path(__file__).with_name("report.css")).read_text()
T = dict(re.findall(r"--([\w-]+):(#[0-9A-Fa-f]{6})", CSS))

# (foreground token, background token, use, large text or graphic)
PAIRS = [
    ("text", "bg", "body text, headings, nav", False), ("text", "card", "text on cards, tables, figures", False),
    ("muted", "bg", "sub-lines, captions", False), ("muted", "card", "table heads, notes on cards", False),
    ("link", "bg", "links, section labels", False), ("link", "card", "links on cards", False),
    ("btntext", "btn", "primary button", False), ("btntext", "btn-hover", "primary button, hover", False),
    ("stat", "bg", "title and stat numbers", True), ("fail", "card", "Fail text and marker", False),
    ("s1", "card", "figure series 1", True), ("s2", "card", "figure series 2", True), ("s3", "card", "figure series 3", True),
    ("muted", "bg", "player time, input border", True), ("track", "bg", "player seek track (unplayed)", True),
    ("track", "card", "player seek track on cards", True), ("link", "bg", "player seek track (played)", True), ("guide", "card", "figure guides (decorative)", None),
    ("rule", "bg", "dividers (decorative)", None),
    ("ok", "card", "bench PASS chip", False), ("fail", "card", "bench FAIL chip", False), ("stat", "card", "bench HARNESS FAULT chip", False),
    ("muted", "card", "bench NOT RUN chip", False), ("ok", "bg", "bench PASS outcome", False), ("fail", "bg", "bench FAIL outcome", False),
    ("stat", "bg", "bench HARNESS FAULT outcome", False),
    ("bg", "link", "3D view, the chosen look", False), ("link", "card", "3D view, look buttons and frame", False),
]


def lum(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def ratio(a, b):
    a, b = sorted([lum(a), lum(b)], reverse=True)
    return (a + 0.05) / (b + 0.05)


failed = 0
print("| Text | Background | Use | Ratio | AA |\n|---|---|---|---|---|")
for fg, bg, use, large in PAIRS:
    r = ratio(T[fg], T[bg])
    if large is None:
        verdict = "decorative, no requirement"
    else:
        ok = r >= (3 if large else 4.5)
        failed += not ok
        verdict = ("pass" if ok else "FAIL") + (" (large/graphic, 3:1)" if large else "")
    print(f"| `--{fg}` {T[fg]} | `--{bg}` {T[bg]} | {use} | {r:.1f} | {verdict} |")
sys.exit(1 if failed else 0)
