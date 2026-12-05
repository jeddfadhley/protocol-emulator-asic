"""Build the GitHub Pages site: the write-up and docs as web pages.

    python3 docs/site/build_site.py <out_dir> [<viewer_dir>]

- docs/writeup.md becomes index.html; the other docs become <name>.html.
- Links between docs point at the .html pages; links to code (../sw/...)
  point at the file on GitHub, so every link works on the site.
- docs/figures, the browser playground (docs/playground) and the timing
  X-ray explorer (docs/xray-explorer, which uses the playground's scripts)
  are copied.
- docs/midi (the MIDI -> PEMU page) is copied.
- The listen page's audio (docs/media/audio/*.mp3; the WAVs stay out) is copied.
- <viewer_dir>, if given, holds a GDS run's tinytapeout.oas, tinytapeout.gds
  and gds_render.png; they are copied and viewer.html opens Tiny Tapeout's
  3D viewer on them.

Needs the `markdown` package (pip install markdown).
"""
import html
import re
import shutil
import sys
from pathlib import Path

import markdown

DOCS = Path(__file__).resolve().parent.parent
REPO = "https://github.com/jeddfadhley/protocol-emulator-asic"
SITE = "https://jeddfadhley.github.io/protocol-emulator-asic/"

# The judges' page (judges.md) has a slot for a short video, marked by an
# HTML comment starting "<!-- VIDEO". Set this to a YouTube or Vimeo link,
# or to a .mp4/.webm file, to show it there; empty shows nothing.
VIDEO_URL = ""
BLOB = REPO + "/blob/main/docs/"
PDK = "ihp-sg13cmos5l"

# (file, page, menu label); the order is the menu order
PAGES = [
    ("judges.md", "judges.html", "For judges"),
    ("writeup.md", "index.html", "Write-up"),
    ("isa.md", "isa.html", "Instruction set"),
    ("programming.md", "programming.html", "Programming"),
    ("new-protocols.md", "new-protocols.html", "Protocols"),
    ("instruments.md", "instruments.html", "Instruments"),
    ("ethernet.md", "ethernet.html", "Ethernet"),
    ("verification.md", "verification.html", "Verification"),
    ("fpga.md", "fpga.html", "FPGA"),
    ("listen.md", "listen.html", "Listen"),
    ("info.md", "info.html", "Datasheet"),
    ("ai-usage.md", "ai-usage.html", "AI usage"),
]
PAGE_OF = {src: page for src, page, _ in PAGES}

# Style: "Ink & Paper" (the user's design system): serif prose on paper,
# condensed caps for labels, mono for numbers, 1px hairline rules, square
# corners, ink links shown by underline, colour only for data.
FONTS = ("https://fonts.googleapis.com/css2?family=Archivo:wght@500;700"
         "&family=Archivo+Narrow:wght@600&family=JetBrains+Mono:wght@400;600"
         "&family=Source+Serif+4:ital,opsz,wght@0,8..60,400;0,8..60,600;1,8..60,400"
         "&display=swap")

CSS = """
:root { --paper:#F3F5F4; --ink:#17191C; --rule:#CFD5D6;
  --model:#B4315C; --market:#2F5D8C; --edge:#1B7A5A;
  --font-serif:"Source Serif 4", Georgia, serif;
  --font-sans:"Archivo", -apple-system, "Segoe UI", sans-serif;
  --font-condensed:"Archivo Narrow", "Archivo", sans-serif;
  --font-mono:"JetBrains Mono", SFMono-Regular, Menlo, Consolas, monospace; }
* { box-sizing:border-box; border-radius:0; }
html { font-size:17px; }
body { margin:0; background:var(--paper); color:var(--ink);
  font-family:var(--font-serif); font-size:1.125rem; line-height:1.65; }
a { color:var(--ink); text-decoration:underline; text-underline-offset:1.75px; }
.lbl, th, caption, .cta, .rail-label, footer {
  font-family:var(--font-condensed); font-weight:600; font-size:11.6875px;
  line-height:17.5px; text-transform:uppercase; letter-spacing:.04em; }

/* navbar: one row on paper, a hairline underneath */
nav { position:sticky; top:0; z-index:1; background:var(--paper);
  border-bottom:1px solid var(--rule); }
nav div { max-width:1083px; margin:0 auto; padding:8.5px 17px;
  display:flex; flex-wrap:wrap; gap:0 15px;
  font-family:var(--font-sans); font-weight:500; font-size:14.875px;
  line-height:24.5px; letter-spacing:.005em; }
nav a { text-decoration:none; padding:4px 0; }
nav a.here { text-decoration:underline; text-underline-offset:4px; }
nav .brand { font-weight:700; margin-right:8px; }

/* page: the 818px measure; the front page adds the 180px fact rail */
.page { max-width:852px; margin:0 auto; padding:34px 17px 68px; }
.page.layout-rail { max-width:1083px; display:grid;
  grid-template-columns:180px minmax(0, 818px); gap:0 51px; }
.rail { font-size:15.9375px; line-height:23.9px; align-self:start;
  position:sticky; top:68px; }
.rail-name { font-family:var(--font-sans); font-weight:700; font-size:18.0625px;
  line-height:27.1px; }
.rail-label { display:block; margin-top:17px; }
.rail-value { display:block; font-family:var(--font-mono); font-size:13.8125px;
  line-height:20.7px; }
.rail .cta { display:block; margin-top:8.5px; }
.rail .cta.first { margin-top:25.5px; }
.rail .cta.judges { margin-top:8.5px; padding:6px 8.5px; border:1px solid var(--ink);
  text-decoration:none; }
.listen audio { width:100%; max-width:520px; margin-top:6px; }
.listen p { margin:0 0 18px; }
@media (max-width:990px) {
  .page.layout-rail { grid-template-columns:1fr; }
  .rail { position:static; display:grid; grid-template-columns:repeat(auto-fill, minmax(150px, 1fr));
    gap:0 17px; padding-bottom:21.25px; margin-bottom:8.5px;
    border-bottom:1px solid var(--rule); }
  .rail-name, .rail .cta.judges { grid-column:1 / -1; }
  .rail .cta.judges { justify-self:start; margin-bottom:8.5px; } }

/* headings: Archivo titles, condensed section heads, no fills */
h1 { font-family:var(--font-sans); font-weight:700; font-size:2.5rem;
  line-height:1.1; letter-spacing:-.02em; margin:0 0 25.5px; }
h2 { font-family:var(--font-sans); font-weight:700; font-size:1.5rem;
  line-height:1.25; letter-spacing:-.01em; margin:51px 0 17px; padding-top:25.5px;
  border-top:1px solid var(--rule); }
h3 { font-family:var(--font-condensed); font-weight:600; font-size:18.0625px;
  line-height:22.6px; letter-spacing:-.005em; margin:34px 0 8.5px; }
h4 { font-family:var(--font-condensed); font-weight:600; font-size:11.6875px;
  text-transform:uppercase; letter-spacing:.04em; margin:25.5px 0 4px; }
p, ul, ol { margin:0 0 17px; }
li { margin:0 0 6px; }
strong { font-weight:600; }
hr { border:0; border-top:1px solid var(--rule); margin:34px 0; }

/* code and numbers: mono; blocks are outlined, never filled */
code { font-family:var(--font-mono); font-size:.8em; }
pre { border:1px solid var(--rule); padding:17px 21.25px; overflow-x:auto;
  line-height:1.3; margin:0 0 25.5px; }
pre code { font-size:13.8125px; }

/* data tables: mono body, label headers over a 2px ink rule, hairline rows */
table { border-collapse:collapse; font-family:var(--font-mono); font-size:14.875px;
  line-height:24.5px; margin:8.5px 0 25.5px; display:block; overflow-x:auto;
  max-width:100%; }
th { text-align:left; border-bottom:2px solid var(--ink); padding:5.95px 17px 5.95px 0;
  vertical-align:bottom; }
td { border-bottom:1px solid var(--rule); padding:5.95px 17px 5.95px 0;
  vertical-align:top; }
td code { font-size:1em; }

/* figures: outlined images, serif captions */
img { max-width:100%; height:auto; display:block; margin:25.5px auto 8.5px;
  border:1px solid var(--rule); }
p > em:only-child { display:block; font-size:15.9375px; line-height:23.9px;
  margin-top:-8.5px; }
svg.fig { display:block; max-width:100%; height:auto; margin:25.5px auto 8.5px;
  border:1px solid var(--rule); }
blockquote { margin:0 0 17px; padding:0 0 0 21.25px; font-style:italic; }

footer { max-width:1083px; margin:0 auto; padding:17px 17px 51px;
  border-top:1px solid var(--rule); }
footer a { text-decoration:underline; }

/* the judges' page: a slot for a short video */
.video { position:relative; aspect-ratio:16 / 9; margin:25.5px 0;
  border:1px solid var(--rule); }
.video iframe, .video video { position:absolute; inset:0; width:100%; height:100%; border:0; }
"""

# The front page's fact rail: label, value. Keep in step with the write-up
# (layout figures from the final gds run, docs/verification.md section 6).
RAIL = [
    ("Chip", "PEMU v4"),
    ("Process", "IHP 130 nm CMOS"),
    ("Slot", "8x4 tiles"),
    ("Die", "1.72 x 0.71 mm"),
    ("Cells", "29,100"),
    ("Memory", "4,096 latches"),
    ("Clock, typical", "50 MHz"),
    ("Clock, worst corner", "49.5 MHz"),
    ("Power", "≈ 10 mW"),
    ("Protocols", "27"),
    ("Chip tests, 3 corners", "126 / 126"),
    ("Timing", "data-independent, proven on the RTL"),
    ("Outside AI tests", "180 / 180 pass"),
    ("Hand-planted bugs caught", "59 / 59"),
    ("Tool-chosen bugs, blind", "271 / 300"),
    ("Planted bugs, outside tests", "56 / 59"),
    ("Layout signed off", "2026-12-02"),
]


def fix_links(text, src):
    """Point each relative link at the right place on the site or GitHub."""
    def repl(m):
        bang, label, target = m.group(1), m.group(2), m.group(3)
        if target.startswith(SITE):            # our own site: keep it relative
            return f"{bang}[{label}]({target[len(SITE):]})"
        if re.match(r"[a-z]+:|#|/", target):
            return m.group(0)
        path, _, frag = target.partition("#")
        frag = "#" + frag if frag else ""
        if path in PAGE_OF:
            new = PAGE_OF[path] + frag
        elif path.startswith(("playground/", "xray-explorer/", "midi/")):
            new = target
        elif path.startswith("figures/") and not path.endswith(".py"):
            new = target
        elif path == "../README.md":
            new = REPO + frag
        else:
            new = BLOB + path + frag   # code: show it on GitHub
        return f"{bang}[{label}]({new})"
    return re.sub(r"(!?)\[([^\]]*)\]\(([^)\s]+)\)", repl, text)


def inline_svg(m):
    """Put an SVG figure into the page, so its text uses the page's fonts."""
    svg = (DOCS / m.group(2)).read_text()
    svg = re.sub(r"^<\?xml[^>]*>\s*|<!DOCTYPE[^>]*>\s*", "", svg)
    svg = re.sub(r"<svg\b", f'<svg class="fig" role="img" aria-label="{m.group(1)}"', svg, count=1)
    return svg


def rail(viewer):
    out = ['<aside class="rail"><div class="rail-name">PEMU</div>',
           '<a class="cta judges" href="judges.html">For judges: a ten-minute tour →</a>']
    for label, value in RAIL:
        out.append(f'<span class="rail-label">{html.escape(label)}</span>'
                   f'<span class="rail-value">{html.escape(value)}</span>')
    out.append('<a class="cta first" href="playground/index.html">Open the playground →</a>')
    out.append('<a class="cta" href="xray-explorer/index.html">Try the timing X-ray →</a>')
    out.append('<a class="cta" href="listen.html">Hear PEMU play →</a>')
    if viewer:
        out.append('<a class="cta" href="viewer.html">The chip in 3D →</a>')
    out.append(f'<a class="cta" href="{REPO}">Source on GitHub →</a></aside>')
    return "".join(out)


def nav(here, viewer):
    links = ['<a class="brand" href="index.html">PEMU</a>']
    for _, page, label in PAGES:
        cls = ' class="here"' if page == here else ""
        links.append(f'<a{cls} href="{page}">{label}</a>')
    links.append('<a href="playground/index.html">Playground</a>')
    links.append('<a href="xray-explorer/index.html">X-ray explorer</a>')
    links.append('<a href="midi/index.html">MIDI to PEMU</a>')
    if viewer:
        links.append('<a href="viewer.html">3D chip</a>')
    links.append(f'<a href="{REPO}">GitHub</a>')
    return "<nav><div>" + "".join(links) + "</div></nav>"


def video_embed():
    """The judges' page video, or nothing when VIDEO_URL is empty."""
    url = VIDEO_URL.strip()
    if not url:
        return ""
    yt = re.search(r"(?:youtu\.be/|youtube\.com/(?:watch\?v=|embed/|shorts/))([\w-]{11})", url)
    vimeo = re.search(r"vimeo\.com/(?:video/)?(\d+)", url)
    if yt:
        src = f"https://www.youtube-nocookie.com/embed/{yt.group(1)}"
    elif vimeo:
        src = f"https://player.vimeo.com/video/{vimeo.group(1)}"
    else:
        return (f'<div class="video"><video controls preload="metadata" '
                f'src="{html.escape(url)}"></video></div>')
    return (f'<div class="video"><iframe src="{src}" title="PEMU in a few minutes" '
            'allow="encrypted-media; picture-in-picture; fullscreen" allowfullscreen '
            'loading="lazy"></iframe></div>')


def page(title, body, here, viewer):
    front = here == "index.html"
    main = (f'<div class="page layout-rail">{rail(viewer)}<main>{body}</main></div>'
            if front else f'<div class="page"><main>{body}</main></div>')
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="{FONTS}">
<style>{CSS}</style></head>
<body>{nav(here, viewer)}{main}
<footer>PEMU, a programmable protocol emulator chip for Tiny Tapeout, IHP 130 nm ·
<a href="{REPO}">Source, tests and layout on GitHub →</a></footer></body></html>
"""


def main(out, viewer_dir=None):
    out = Path(out)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    viewer = False
    if viewer_dir:
        names = ["tinytapeout.oas", "tinytapeout.gds", "gds_render.png"]
        if all((Path(viewer_dir) / n).exists() for n in names):
            for n in names:
                shutil.copy(Path(viewer_dir) / n, out / n)
            viewer = True
        else:
            print("no layout files in", viewer_dir, "- site built without the 3D viewer")

    for src, dst, _ in PAGES:
        text = fix_links((DOCS / src).read_text(), src)
        md = markdown.Markdown(extensions=["tables", "fenced_code", "toc", "sane_lists"])
        body = md.convert(text)
        body = re.sub(r"<!-- VIDEO.*?-->", lambda _: video_embed(), body)
        body = re.sub(r'<img alt="([^"]*)" src="(figures/[^"]+\.svg)" ?/?>', inline_svg, body)
        m = re.search(r"^#\s+(.+)$", text, re.M)
        title = re.sub(r"[`*]", "", m.group(1)) if m else "PEMU"
        (out / dst).write_text(page(title, body, dst, viewer))

    shutil.copytree(DOCS / "figures", out / "figures",
                    ignore=shutil.ignore_patterns("*.py", "__pycache__"))
    shutil.copytree(DOCS / "playground", out / "playground",
                    ignore=shutil.ignore_patterns("*.py", "__pycache__", "check*.js",
                                                  "template.html"))
    (out / "media" / "audio").mkdir(parents=True)
    for mp3 in sorted((DOCS / "media" / "audio").glob("*.mp3")):   # the listen page's audio
        shutil.copy(mp3, out / "media" / "audio" / mp3.name)
    shutil.copytree(DOCS / "midi", out / "midi")      # the MIDI -> PEMU page
    shutil.copytree(DOCS / "xray-explorer", out / "xray-explorer",
                    ignore=shutil.ignore_patterns("check*.js"))
    if viewer:
        (out / "viewer.html").write_text(f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Opening the 3D viewer...</title></head>
<body><p>Opening Tiny Tapeout's 3D viewer...</p><script>
var oas = new URL("tinytapeout.oas", location.href).href;
location.href = "https://gds-viewer.tinytapeout.com/?pdk={PDK}&model=" + encodeURIComponent(oas);
</script></body></html>
""")
    (out / ".nojekyll").write_text("")
    print("site in", out, "with 3D viewer" if viewer else "")


if __name__ == "__main__":
    main(*sys.argv[1:3])
