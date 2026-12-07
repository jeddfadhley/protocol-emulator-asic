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
  and gds_render.png; they are copied and viewer.html shows Tiny Tapeout's
  3D viewer on them, in a frame under the site's menu.
- One site: every page, the standalone tools included, has the same menu
  and footer (the tools get theirs here, at build time: skin()).

Needs the `markdown` package (pip install markdown).
"""
import html
import json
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
    ("judges.md", "judges.html", "10-minute tour"),
    ("writeup.md", "index.html", "Write-up"),
    ("isa.md", "isa.html", "Instruction set"),
    ("programming.md", "programming.html", "Programming"),
    ("new-protocols.md", "new-protocols.html", "Protocols"),
    ("instruments.md", "instruments.html", "Instruments"),
    ("ethernet.md", "ethernet.html", "Ethernet"),
    ("verification.md", "verification.html", "Verification"),
    ("fpga.md", "fpga.html", "FPGA"),
    ("listen.md", "listen.html", "Listen"),
    ("band.md", "band.html", "The band"),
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
.lbl, th, caption, .cta, .rail-label {
  font-family:var(--font-condensed); font-weight:600; font-size:11.6875px;
  line-height:17.5px; text-transform:uppercase; letter-spacing:.04em; }

.skip { position:absolute; left:-999px; top:0; background:var(--paper); padding:6px 10px; z-index:3; }
.skip:focus { left:8px; top:8px; }
:focus-visible { outline:2px solid var(--ink); outline-offset:2px; }
h2, h3, h4 { scroll-margin-top:96px; }

/* page: the 818px measure; the front page adds the 180px fact rail */
.page { max-width:852px; margin:0 auto; padding:34px 17px 68px; }
.page.layout-rail { max-width:1083px; display:grid;
  grid-template-columns:190px minmax(0, 818px); gap:0 41px; }
.rail { font-size:15.9375px; line-height:23.9px; align-self:start;
  position:sticky; top:68px; }
.rail-name { font-family:var(--font-sans); font-weight:700; font-size:18.0625px;
  line-height:27.1px; }
.rail-label { display:block; margin-top:17px; }
.rail-value { display:block; font-family:var(--font-sans); font-size:14.875px;
  line-height:21px; }
.rail .cta { display:block; margin-top:8.5px; }
.rail .cta.first { margin-top:25.5px; }
.rail .cta.judges { margin-top:8.5px; padding:6px 8.5px; border:1px solid var(--ink);
  text-decoration:none; }
.listen audio { width:100%; max-width:520px; margin-top:6px; }
/* the site's audio player (PLAYER_JS turns every <audio controls> into one):
   a play button, a bar to scrub, the time; ink on paper, square, light only */
.player { display:flex; align-items:center; gap:12px; max-width:560px; margin:8px 0 4px;
  padding:8px 12px 8px 8px; border:1px solid var(--ink); background:#fff; color-scheme:light;
  font-family:var(--font-sans); font-size:13.6px; line-height:1; }
.player button { flex:none; width:40px; height:40px; display:grid; place-items:center; padding:0;
  border:1px solid var(--ink); background:var(--ink); color:var(--paper); cursor:pointer; }
.player button:hover { background:#fff; color:var(--ink); }
.player button svg { width:16px; height:16px; fill:currentColor; }
.player .pl-name { font-family:var(--font-condensed); font-weight:600; font-size:11.6875px;
  text-transform:uppercase; letter-spacing:.04em; white-space:nowrap; }
.player input[type=range] { flex:1; min-width:60px; height:24px; margin:0; background:transparent;
  -webkit-appearance:none; appearance:none; cursor:pointer;
  --pl-fill:0%; }
.player input[type=range]::-webkit-slider-runnable-track { height:4px;
  background:linear-gradient(to right, var(--ink) var(--pl-fill), var(--rule) var(--pl-fill)); }
.player input[type=range]::-moz-range-track { height:4px; background:var(--rule); }
.player input[type=range]::-moz-range-progress { height:4px; background:var(--ink); }
.player input[type=range]::-webkit-slider-thumb { -webkit-appearance:none; width:10px; height:18px;
  margin-top:-7px; background:var(--ink); border:0; border-radius:0; }
.player input[type=range]::-moz-range-thumb { width:10px; height:18px; background:var(--ink);
  border:0; border-radius:0; }
.player .pl-time { flex:none; font-family:var(--font-mono); font-size:12.75px; color:#4A5157;
  font-variant-numeric:tabular-nums; }
@media (max-width:480px) { .player .pl-name { display:none; } }
.listen p { margin:0 0 18px; }
@media (max-width:990px) {
  /* the text first; the facts follow as a label / value list */
  .page.layout-rail { grid-template-columns:minmax(0, 1fr); }
  .page.layout-rail main { order:1; }
  .rail { order:2; position:static; display:grid;
    grid-template-columns:minmax(0, max-content) minmax(0, 1fr); gap:2px 17px; align-items:baseline;
    margin-top:34px; padding-top:25.5px; border-top:1px solid var(--rule); }
  .rail-label { margin-top:0; }
  .rail-value { overflow-wrap:anywhere; }
  .rail-name, .rail .cta { grid-column:1 / -1; justify-self:start; }
  .rail .cta.judges { margin-bottom:8.5px; } }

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
:not(pre) > code { overflow-wrap:anywhere; }   /* long calls wrap on phones */
pre { border:1px solid var(--rule); padding:17px 21.25px; overflow-x:auto;
  line-height:1.3; margin:0 0 25.5px; }
pre code { font-size:13.8125px; }

/* data tables: mono body, label headers over a 2px ink rule, hairline rows */
table { border-collapse:collapse; font-family:var(--font-sans); font-size:15.3px;
  line-height:23px; font-variant-numeric:tabular-nums; margin:8.5px 0 25.5px; display:block; overflow-x:auto;
  max-width:100%; }
th { text-align:left; border-bottom:2px solid var(--ink); padding:5.95px 17px 5.95px 0;
  vertical-align:bottom; }
td { border-bottom:1px solid var(--rule); padding:5.95px 17px 5.95px 0;
  vertical-align:top; }
td code { font-size:.88em; }

/* figures: outlined images, serif captions */
img { max-width:100%; height:auto; display:block; margin:25.5px auto 8.5px;
  border:1px solid var(--rule); }
p.caption { font-size:15.9375px; line-height:23.9px; margin-top:-8.5px; }

/* "where to start": the pages to open, as outlined labels */
.start { display:flex; flex-wrap:wrap; gap:8.5px; margin:0 0 25.5px; padding:0; list-style:none; }
.start li { margin:0; }
.start a { display:block; font-family:var(--font-condensed); font-weight:600; font-size:11.6875px;
  line-height:17.5px; text-transform:uppercase; letter-spacing:.04em; text-decoration:none;
  border:1px solid var(--rule); padding:6px 10px; }
.start a:hover { border-color:var(--ink); }
.start a.first { border-color:var(--ink); background:var(--ink); color:var(--paper); }
.start a small { font:inherit; text-transform:none; letter-spacing:0; font-weight:500;
  font-family:var(--font-sans); opacity:.8; margin-left:4px; }

/* short screen recordings and animations: silent loops */
video.clip { display:block; width:100%; height:auto; margin:25.5px auto 8.5px;
  border:1px solid var(--rule); background:var(--paper); }
svg.fig { display:block; max-width:100%; height:auto; margin:25.5px auto 8.5px;
  border:1px solid var(--rule); }
blockquote { margin:0 0 17px; padding:0 0 0 21.25px; font-style:italic; }


/* the front page's hero: claim, three result tiles, one primary action, the diagram */
.hero { max-width:1083px; margin:0 auto; padding:42px 17px 0; }
.hero .eyebrow { font-family:var(--font-condensed); font-weight:600; font-size:12.5px;
  text-transform:uppercase; letter-spacing:.05em; margin:0 0 12px; }
.hero h1 { font-size:2.6rem; margin:0 0 14px; }
.hero .claim { font-size:1.3rem; line-height:1.5; max-width:46em; margin:0 0 28px; }
.hero-top { display:grid; grid-template-columns:minmax(0, 1.15fr) minmax(0, 1fr); gap:8px 26px;
  align-items:center; }
.hero-chip { margin:0 0 20px; padding:0; border:0; background:none; box-shadow:none; }
.hero-chip img, .hero-chip video { display:block; width:100%; height:auto; margin:0; padding:0; border:0;
  background:none; mix-blend-mode:multiply; }
@media (max-width:990px) { .hero-top { grid-template-columns:minmax(0, 1fr); }
  .hero-chip { max-width:640px; margin:-12px auto 18px; } }
.tiles { display:grid; grid-template-columns:repeat(3, minmax(0, 1fr)); gap:17px; margin:0 0 26px; }
.tile { display:block; text-decoration:none; background:#fff; border:1px solid var(--rule);
  border-top:4px solid var(--model); padding:16px 18px 18px; }
.tile:nth-child(2) { border-top-color:var(--market); }
.tile:nth-child(3) { border-top-color:var(--edge); }
.tile:hover { border-color:var(--ink); border-top-color:inherit; }
.tile .big { display:block; font-family:var(--font-sans); font-weight:700; font-size:2.6rem;
  line-height:1.05; letter-spacing:-.02em; }
.tile .what { display:block; font-family:var(--font-sans); font-weight:700; font-size:1.02rem;
  line-height:1.3; margin:6px 0 8px; }
.tile .how { display:block; font-size:.92rem; line-height:1.45; }
.actions { display:flex; flex-wrap:wrap; gap:12px 20px; align-items:center; margin:0 0 8px; }
.btn { font-family:var(--font-sans); font-weight:700; font-size:1.02rem; text-decoration:none;
  padding:12px 20px; border:1px solid var(--ink); }
.btn.primary { background:var(--ink); color:var(--paper); }
.btn.primary:hover { background:#000; }
.btn.second { border:0; padding:12px 0; text-decoration:underline; text-underline-offset:3px; font-weight:500; }
.hero svg.fig { max-width:min(860px, 100%); margin:30px auto 8.5px; }
.hero p.caption { max-width:860px; margin:0 auto; }
@media (max-width:760px) {
  .hero { padding-top:26px; }
  .hero h1 { font-size:2.05rem; }
  .hero .claim { font-size:1.12rem; }
  .tiles { grid-template-columns:minmax(0, 1fr); gap:12px; }
  .tile .big { font-size:2.1rem; } }

/* the judges' page: a slot for a short video */
.video { position:relative; aspect-ratio:16 / 9; margin:25.5px 0;
  border:1px solid var(--rule); }
.video iframe, .video video { position:absolute; inset:0; width:100%; height:100%; border:0; }
"""

# The site's menu and footer. Every page has them: the markdown pages, and
# the standalone tools (playground, X-ray explorer, MIDI page, 3D viewer),
# which get them added when the site is built (skin() below). So this CSS
# is self-contained: its own fonts and colours, and selectors specific
# enough to win over a tool page's own `nav`, `a` or `.lbl` rules.
SITE_CSS = """
nav.sitenav, footer.sitefoot { --sn-paper:#F3F5F4; --sn-ink:#17191C; --sn-rule:#CFD5D6;
  --sn-sans:"Archivo", -apple-system, "Segoe UI", sans-serif;
  --sn-cond:"Archivo Narrow", "Archivo", sans-serif; box-sizing:border-box; }
nav.sitenav *, footer.sitefoot * { box-sizing:border-box; }
/* navbar: two rows on paper, a hairline underneath */
nav.sitenav { position:sticky; top:0; z-index:5; background:var(--sn-paper); color:var(--sn-ink);
  border-bottom:1px solid var(--sn-rule); margin:0; padding:0; text-transform:none; }
nav.sitenav > div { max-width:1083px; margin:0 auto; padding:8.5px 17px;
  display:flex; flex-wrap:wrap; align-items:baseline; gap:0 15px; overflow:visible;
  font-family:var(--sn-sans); font-weight:500; font-size:14.875px; font-style:normal;
  line-height:24.5px; letter-spacing:.005em; text-transform:none; }
nav.sitenav a { color:var(--sn-ink); text-decoration:none; padding:4px 0; background:none; border:0;
  font:inherit; letter-spacing:inherit; }
nav.sitenav > div.ref { padding-top:0; font-size:13.8125px; }
nav.sitenav .lbl { font-family:var(--sn-cond); font-weight:600; font-size:11.6875px; line-height:17.5px;
  text-transform:uppercase; letter-spacing:.04em; color:var(--sn-ink); margin-right:-4px; }
nav.sitenav .gh { margin-left:auto; }
nav.sitenav a.here { text-decoration:underline; text-underline-offset:4px; }
nav.sitenav a:hover { text-decoration:underline; text-underline-offset:4px; }
nav.sitenav .brand { font-weight:700; margin-right:8px; }
nav.sitenav a:focus-visible { outline:2px solid var(--sn-ink); outline-offset:2px; }
@media (max-width:700px) {
  nav.sitenav { position:static; }
  nav.sitenav > div { flex-wrap:wrap; gap:0 13px; padding:6px 16px; }
  nav.sitenav .gh { margin-left:0; } }
footer.sitefoot { max-width:1083px; margin:0 auto; padding:17px 17px 51px; color:var(--sn-ink);
  border-top:1px solid var(--sn-rule); background:none;
  font-family:var(--sn-cond); font-weight:600; font-size:11.6875px; font-style:normal;
  line-height:17.5px; text-transform:uppercase; letter-spacing:.04em; }
footer.sitefoot a { color:var(--sn-ink); text-decoration:underline; text-underline-offset:1.75px; }
/* phones: wide figures scroll sideways in their own box (FIG_JS) */
.figscroll { overflow-x:auto; -webkit-overflow-scrolling:touch; margin:17px 0 0; border:1px solid var(--rule); background:#fff; }
.figscroll svg.fig { min-width:680px; max-width:none; margin:0; }
.figfull { display:inline-block; margin:4px 0 8.5px; font-family:var(--font-sans); font-size:13.6px; }
/* "Verify it yourself" box on the tour */
.verify { border:1px solid var(--ink); background:#fff; padding:8.5px 17px 4px; margin:17px 0 25.5px; }
.verify pre { margin:8.5px 0; }
.verify dt { font-family:var(--font-condensed); font-weight:600; font-size:11.6875px; text-transform:uppercase;
  letter-spacing:.04em; margin-top:8.5px; }
.verify dd { margin:0 0 4px; }
/* jargon: dotted underline; definition on hover, focus or tap (GLOSS_JS) */
abbr.gl { position:relative; text-decoration:underline dotted var(--rule); text-decoration-thickness:1.5px;
  text-underline-offset:3px; cursor:help; }
abbr.gl:hover, abbr.gl:focus { text-decoration-color:var(--ink); outline:none; }
abbr.gl .gl-d { display:none; position:absolute; left:0; top:calc(100% + 6px); z-index:5; width:max-content;
  max-width:300px; padding:6px 10px; background:#fff; color:var(--ink); border:1px solid var(--ink);
  font-family:var(--font-sans); font-size:13.6px; line-height:1.45; font-weight:400; font-style:normal;
  text-transform:none; letter-spacing:0; white-space:normal; }
abbr.gl:hover .gl-d, abbr.gl:focus .gl-d, abbr.gl.open .gl-d { display:block; }
@media (max-width:640px) {
  abbr.gl .gl-d { position:fixed; left:16px; right:16px; top:auto; bottom:16px; width:auto; max-width:none; }
}
details.sec { border-top:1px solid var(--rule); }
details.sec > summary { cursor:pointer; list-style:none; display:flex; align-items:baseline; gap:10px; }
details.sec > summary::-webkit-details-marker { display:none; }
details.sec > summary::before { content:"+"; font-family:var(--font-mono); font-size:1.1rem; width:1ch; flex:none; }
details.sec[open] > summary::before { content:"\2212"; }
details.sec > summary h2 { margin:17px 0; border:0; padding:0; font-size:1.35rem; }
.foldnote { font-family:var(--font-sans); font-size:14.875px; color:#5A6168; margin-top:34px; }
.foldnote button { font:inherit; color:var(--ink); background:none; border:0; padding:0; text-decoration:underline;
  text-underline-offset:1.75px; cursor:pointer; }
.tfilter { display:flex; align-items:center; gap:12px; margin:8.5px 0; }
.tfilter input { flex:1; max-width:420px; font:inherit; font-family:var(--font-sans); font-size:15px; padding:6px 10px;
  border:1px solid var(--ink); background:#fff; color:var(--ink); }
.tfilter .tf-n { font-family:var(--font-sans); font-size:13.6px; color:#5A6168; }
dl.glossary { display:grid; grid-template-columns:max-content 1fr; gap:4px 17px; font-size:1rem; }
dl.glossary dt { font-family:var(--font-sans); font-weight:700; }
dl.glossary dd { margin:0; }
@media (max-width:640px) { dl.glossary { grid-template-columns:1fr; gap:0; } dl.glossary dd { margin-bottom:8.5px; } }
"""

# Clips in the docs are GIFs (GitHub shows them); the site plays the
# matching MP4 from docs/media/clips instead: a tenth of the size.
CLIPS = DOCS / "media" / "clips"
START = [   # "where to start", on the front and judges' pages: (link, label, note)
    ("playground/index.html#tour", "Guided tour", "5 min"),
    ("playground/index.html", "Playground", "program the chip"),
    ("xray-explorer/index.html", "Timing X-ray", "measure a receiver"),
    ("listen.html", "Listen", "the chip plays music"),
    ("midi/index.html", "MIDI to PEMU", "your own song"),
]


def start_row(here):
    out = ['<ul class="start" aria-label="Where to start">']
    for i, (href, label, note) in enumerate(START):
        cls = ' class="first"' if i == 0 else ""
        out.append(f'<li><a{cls} href="{href}">{label}<small>{note}</small></a></li>')
    if here != "judges.html":
        out.append('<li><a href="judges.html">For judges<small>the ten-minute tour</small></a></li>')
    return "".join(out) + "</ul>"


def clip(m):
    """A GIF from docs/media/clips becomes a silent looping MP4 video."""
    alt, name = m.group(1), m.group(2)
    mp4 = CLIPS / (name + ".mp4")
    if not mp4.exists():
        return m.group(0)
    still = CLIPS / (name + "-still.png")
    poster = f' poster="media/clips/{still.name}"' if still.exists() else ""
    return (f'<video class="clip" src="media/clips/{name}.mp4"{poster} autoplay muted loop playsinline '
            f'preload="metadata" aria-label="{alt}" title="{alt}"></video>')

# The front page's fact rail: label, value. Keep in step with the write-up
# (layout figures from the final gds run, docs/verification.md section 6).
RAIL = [
    ("Process", "IHP 130 nm CMOS"),
    ("Slot", "8 × 4 Tiny Tapeout tiles"),
    ("Die", "1.72 × 0.71 mm"),
    ("Engines", "3, each 512 × 16 SRAM"),
    ("Packet RAM", "1,024 × 16, with DMA"),
    ("Clock", "50 MHz, slow corner"),
    ("Power", "≈ 10–13 mW (estimated)"),
    ("Sign-off", "DRC, LVS, precheck pass"),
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
        elif path.startswith(("playground/", "xray-explorer/", "midi/", "media/clips/", "media/render/")):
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
    svg = re.sub(r"<svg\b", f'<svg class="fig" role="img" aria-label="{m.group(1)}" data-src="{m.group(2)}"',
                 svg, count=1)
    return svg


def rail(viewer):
    out = ['<aside class="rail" aria-label="Chip facts"><div class="rail-name">The chip</div>']
    for label, value in RAIL:
        out.append(f'<span class="rail-label">{html.escape(label)}</span>'
                   f'<span class="rail-value">{html.escape(value)}</span>')
    if viewer:
        out.append('<a class="cta first" href="viewer.html">The layout in 3D →</a>')
    out.append(f'<a class="cta{"" if viewer else " first"}" href="{REPO}">Source on GitHub →</a></aside>')
    return "".join(out)


# The 3D render of the v5 layout beside the claim (docs/media/render, made on the
# home PC's GPU by pemu-builds' render3d workflow); multiply blends its white into the paper.
HEROCHIP = ('<picture><source srcset="media/render/pemu-v5-hero-1200.webp" type="image/webp">'
            '<img src="media/render/pemu-v5-hero-1200.jpg" width="1200" height="675" '
            'alt="A 3D render of the PEMU v5 layout: gold top-metal power straps over blue and copper '
            'wiring, with the four SRAM macros along one edge"></picture>')

# The front page's first screen. Every figure here is in the write-up below
# (stranger/README.md, docs/v5-layout-notes.md, sw/pemu/nn/ROUND7.md).
HERO = """<header class="hero">
<div class="hero-top"><div class="hero-text">
<p class="eyebrow">An entry to the Jane Street protocol emulator ASIC competition · Tiny Tapeout · IHP 130 nm</p>
<h1>PEMU: protocols in firmware, timing in hardware</h1>
<p class="claim">A chip with no protocol built in. Three small engines run short programs that drive
and sample pins exact to the clock, so a protocol nobody planned for is a new program, not new
silicon, and it is proven that data cannot move an edge.</p></div>
<figure class="hero-chip">HEROCHIP</figure></div>
<div class="tiles">
<a class="tile" href="STRANGER"><span class="big">10 / 10</span>
<span class="what">random protocols, sigrok-confirmed (on the reference model)</span>
<span class="how">A public random draw picked ten protocols; fresh AI agents wrote them from the manual
alone, with no host help; the real sigrok-cli judged the pins.</span></a>
<a class="tile" href="RUN"><span class="big">50 MHz</span>
<span class="what">signed off; Tiny Tapeout precheck passes</span>
<span class="how">At the slow corner (1.08 V, 125 °C) after full routing, with 2.13 ns to spare.
DRC, LVS and gate-level test pass.</span></a>
<a class="tile" href="#a-neural-recogniser-on-a-protocol-chip"><span class="big">On-chip</span>
<span class="what">neural net names unknown wires</span>
<span class="how">A tiny integer network, run as firmware on the three engines, listens to a wire,
names its protocol and loads the decoder.</span></a>
</div>
<div class="actions"><a class="btn primary" href="judges.html">Take the 10-minute tour →</a>
<a class="btn second" href="playground/index.html#tour">or try the chip in your browser</a></div>
DIAGRAM
</header>""".replace("STRANGER", "#the-stranger-test").replace(
    "RUN", REPO + "/actions/runs/47723215536").replace("HEROCHIP", HEROCHIP)



MAIN = ("judges.html", "index.html", "listen.html")   # the top row; the rest are reference


def nav(here, viewer, up=""):
    """The menu; `here` (a path from the site root) is underlined; `up` is
    the way back to the root from a page in a folder ("../")."""
    def link(page, label, cls=""):
        if page == here and cls != "brand":
            cls = (cls + " here").strip()
        attrs = (f' class="{cls}"' if cls else "") + (' aria-current="page"' if page == here and cls != "brand" else "")
        href = page if page.startswith("http") else up + page
        return f'<a{attrs} href="{href}">{label}</a>'
    label = {page: name for _, page, name in PAGES}
    top = [link("index.html", "PEMU", "brand"), link("index.html", label["index.html"]),
           link("judges.html", label["judges.html"]), link("playground/index.html", "Playground"),
           link("xray-explorer/index.html", "X-ray explorer"), link("listen.html", label["listen.html"])]
    if viewer:
        top.append(link("viewer.html", "3D chip"))
    ref = link("reference.html", "Reference")
    if here in REF_PAGES or here == "midi/index.html":   # a reference page: Reference is where you are
        ref = ref.replace('<a href', '<a class="here" href', 1)
    top.append(ref)
    top.append(link(REPO, "GitHub", "gh"))
    return '<nav class="sitenav" aria-label="Site"><div>' + "".join(top) + "</div></nav>"


def footer(up=""):
    return (f'<footer class="sitefoot">PEMU, a programmable protocol emulator chip for Tiny Tapeout, '
            f'IHP 130 nm · <a href="{REPO}">Source, tests and layout on GitHub →</a> · '
            f'<a href="{up}index.html">Back to the start</a></footer>')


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


DESC = ("PEMU, an entry to the Jane Street protocol emulator ASIC competition: a Tiny Tapeout chip "
        "design whose three engines run any protocol as firmware, with timing proven exact to the clock.")


def page(title, body, here, viewer):
    front = here == "index.html"
    hero = ""
    if front:   # the hero takes the page's h1 and the first figure (the block diagram)
        body = re.sub(r"<h1[^>]*>.*?</h1>\s*", "", body, count=1, flags=re.S)
        # the standfirst before the diagram says what the hero says: drop it
        body = re.sub(r'^\s*<p class="caption">.*?</p>\s*', "", body, count=1, flags=re.S)
        # the block diagram now stays in "How it works", in the one long scroll
        hero = HERO.replace("DIAGRAM", "")
    main = (f'{hero}<div class="page layout-rail">{rail(viewer)}<main id="content">{body}</main></div>'
            if front else f'<div class="page"><main id="content">{body}</main></div>')
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<meta name="description" content="{DESC}">
<meta property="og:title" content="{html.escape(title)}">
<meta property="og:description" content="{DESC}">
<meta property="og:type" content="website">
<meta property="og:url" content="{SITE}{"" if front else here}">
<meta property="og:image" content="{SITE}og.jpg">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="A 3D render of the PEMU v5 chip layout">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{html.escape(title)}">
<meta name="twitter:description" content="{DESC}">
<meta name="twitter:image" content="{SITE}og.jpg">
<link rel="icon" href="favicon.svg" type="image/svg+xml">
<link rel="icon" href="favicon-32.png" sizes="32x32" type="image/png">
<link rel="apple-touch-icon" href="apple-touch-icon.png">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="{FONTS}">
<style>{CSS}{SITE_CSS}</style></head>
<body><a class="skip" href="#content">Skip to the text</a>{nav(here, viewer)}{main}
<script>if (matchMedia("(prefers-reduced-motion: reduce)").matches)
document.querySelectorAll("video.clip").forEach(function (v) {{ v.removeAttribute("autoplay"); v.pause(); v.controls = true; }});</script>
<script>{PLAYER_JS}</script>
<script>{FIG_JS}</script>
<script>{FOLD_JS}</script>
<script>var GLOSS = {json.dumps(GLOSSARY)};{GLOSS_JS}</script>
{footer()}</body></html>
"""


# The site's audio player: every <audio controls> on a page becomes a play
# button, a bar to scrub (a range input: arrow keys work) and the time, in
# the site's style (CSS .player). The <audio> stays in the page, so other
# scripts (the listen page's piano roll) still follow its currentTime.
PLAYER_JS = r"""
(function () {
  var PLAY = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 1.5v13l11-6.5z"/></svg>';
  var PAUSE = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 1.5h3.5v13H3zM9.5 1.5H13v13H9.5z"/></svg>';
  function mmss(t) { t = Math.max(0, Math.floor(t || 0)); return Math.floor(t / 60) + ":" + ("0" + t % 60).slice(-2); }
  document.querySelectorAll("audio[controls]").forEach(function (a) {
    var name = a.getAttribute("data-title") || "";
    if (!name) { var b = a.closest("p") && a.closest("p").querySelector("b"); if (b) name = b.textContent; }
    var box = document.createElement("div"); box.className = "player";
    var btn = document.createElement("button"); btn.type = "button";
    btn.setAttribute("aria-label", "Play" + (name ? " " + name : "")); btn.innerHTML = PLAY;
    var bar = document.createElement("input"); bar.type = "range"; bar.min = 0; bar.max = 1000; bar.value = 0;
    bar.step = 1; bar.setAttribute("aria-label", "Position" + (name ? " in " + name : ""));
    var time = document.createElement("span"); time.className = "pl-time"; time.textContent = "0:00";
    box.appendChild(btn);
    if (name) { var n = document.createElement("span"); n.className = "pl-name"; n.textContent = name; box.appendChild(n); }
    box.appendChild(bar); box.appendChild(time);
    a.controls = false; a.preload = "metadata"; a.hidden = true;
    a.parentNode.insertBefore(box, a);
    var dragging = false;
    function show() {
      var d = a.duration || 0, f = d ? a.currentTime / d : 0;
      if (!dragging) bar.value = Math.round(f * 1000);
      bar.style.setProperty("--pl-fill", (bar.value / 10) + "%");
      bar.setAttribute("aria-valuetext", mmss(a.currentTime) + " of " + mmss(d));
      time.textContent = mmss(a.currentTime) + " / " + mmss(d);
    }
    function state() {
      var on = !a.paused;
      btn.innerHTML = on ? PAUSE : PLAY;
      btn.setAttribute("aria-label", (on ? "Pause" : "Play") + (name ? " " + name : ""));
    }
    btn.addEventListener("click", function () {
      if (a.paused) {
        document.querySelectorAll("audio").forEach(function (o) { if (o !== a) o.pause(); });
        a.play();
      } else a.pause();
    });
    bar.addEventListener("input", function () {
      dragging = true;
      if (a.duration) a.currentTime = bar.value / 1000 * a.duration;
      bar.style.setProperty("--pl-fill", (bar.value / 10) + "%");
    });
    bar.addEventListener("change", function () { dragging = false; show(); });
    ["timeupdate", "loadedmetadata", "durationchange", "seeked"].forEach(function (e) { a.addEventListener(e, show); });
    ["play", "pause", "ended"].forEach(function (e) { a.addEventListener(e, state); });
    show();
  });
})();
"""


INFO_GLANCE = "# Datasheet\n\n## At a glance\n\n| | |\n|---|---|\n" + "".join(
    f"| {k} | {v} |\n" for k, v in RAIL) + """| Host interface | SPI (mode 0) on ui[4:6] and uo[7] |

![PEMU pinout: inputs ui 0-7 with the host SPI pins, outputs uo 0-7 with MISO, and eight bidirectional engine pins](figures/v5-pinout.svg)

The Tiny Tapeout datasheet text follows.
"""


# Reference pages read in one screen: "At a glance" (the first h2) stays open;
# every other h2 section folds into a <details> whose summary is the heading.
# Sections named in OPEN stay open too. Links to an anchor open its section.
REF_PAGES = {p for _, p, _ in PAGES} - {"index.html", "judges.html", "listen.html"}
OPEN = {"new-protocols.html": {"every-program-with-its-size"}}


def fold(body, page):
    parts = re.split(r"(?=<h2[ >])", body)
    out = [parts[0]]
    for k, sec in enumerate(parts[1:]):
        m = re.match(r'<h2(?: id="([^"]*)")?>(.*?)</h2>', sec, re.S)
        if not m or k == 0 or m.group(1) in OPEN.get(page, ()):
            out.append(sec)
            continue
        out.append(f'<details class="sec"><summary>{m.group(0)}</summary>{sec[m.end():]}</details>')
    if len(parts) > 2:
        out.insert(2, '<p class="foldnote">The sections below are folded: click a heading to open it, '
                      'or <button type="button" class="openall">open every section</button>.</p>')
    return "".join(out)


FOLD_JS = r"""
(function () {
  function openTo(id) {
    var t = id && document.getElementById(decodeURIComponent(id)); if (!t) return;
    for (var e = t; e; e = e.parentElement) if (e.nodeName === "DETAILS") e.open = true;
    t.scrollIntoView();
  }
  openTo(location.hash.slice(1));
  addEventListener("hashchange", function () { openTo(location.hash.slice(1)); });
  document.querySelectorAll(".openall").forEach(function (b) {
    b.addEventListener("click", function () {
      var all = document.querySelectorAll("details.sec"), open = [].some.call(all, function (d) { return !d.open; });
      all.forEach(function (d) { d.open = open; });
      b.textContent = open ? "fold every section" : "open every section";
    });
  });
  // a table filter: <div class="tfilter"></div> filters the next table's rows
  document.querySelectorAll(".tfilter").forEach(function (box) {
    var t = box; while (t && t.nodeName !== "TABLE") t = t.nextElementSibling;
    if (!t) return;
    var inp = document.createElement("input"); inp.type = "search"; inp.placeholder = "Filter: type a protocol, e.g. CAN or infrared";
    inp.setAttribute("aria-label", "Filter the table"); box.appendChild(inp);
    var n = document.createElement("span"); n.className = "tf-n"; box.appendChild(n);
    function go() {
      var q = inp.value.trim().toLowerCase(), shown = 0, rows = t.tBodies[0].rows;
      [].forEach.call(rows, function (r) { var hit = !q || r.textContent.toLowerCase().indexOf(q) >= 0;
        r.hidden = !hit; if (hit) shown++; });
      n.textContent = q ? shown + " of " + rows.length + " rows" : "";
    }
    inp.addEventListener("input", go);
  });
})();
"""

# Phones: a wide figure keeps its size and scrolls sideways in its own box,
# with a link to the full SVG (which the phone can pinch-zoom).
FIG_JS = r"""
(function () {
  if (!matchMedia("(max-width: 640px)").matches) return;
  document.querySelectorAll("svg.fig[data-src]").forEach(function (s) {
    var box = document.createElement("div"); box.className = "figscroll";
    s.parentNode.insertBefore(box, s); box.appendChild(s);
    var a = document.createElement("a"); a.className = "figfull"; a.href = s.getAttribute("data-src");
    a.textContent = "Scroll the figure sideways, or open it full size \u2197"; box.parentNode.insertBefore(a, box.nextSibling);
  });
})();
"""

# Jargon: the first use on a page gets a dotted underline; hover, focus or
# tap shows the definition (no title attribute, so no second, native tooltip).
GLOSSARY = {
    "FIFO": "First in, first out: a small queue between the host and an engine.",
    "side-set": "Setting a few pins as a side effect of any instruction, at no extra time.",
    "PDM": "Pulse-density modulation: a level or a sound carried by how often one pin is high.",
    "DMA": "Direct memory access: words move between the packet RAM and an engine without the program copying them.",
    "MAC": "Multiply-accumulate unit: multiplies two numbers and adds the result to a running total.",
    "LFSR": "Linear-feedback shift register: a shift register fed back from its own bits; CRCs are built on one.",
    "CRC": "Cyclic redundancy check: a checksum a protocol appends so the receiver can detect errors.",
    "lockstep": "Two implementations run side by side and are compared on every clock.",
    "gate-level": "Simulating the chip as the logic gates the layout tools produced, not its source code.",
    "precheck": "Tiny Tapeout's automatic checks that a design follows the shuttle's rules.",
    "slack": "Time left over on the slowest path in a clock period; positive means the clock speed is met.",
    "RTL": "Register-transfer level: the chip's design written as code (Verilog), before it becomes gates.",
    "k-induction": "A proof method that shows a property holds in every reachable state, not only the first few clocks.",
    "sigrok": "An open-source logic-analyser project; its protocol decoders were written by other people.",
    "drand": "A public randomness beacon: nobody can know its next value in advance.",
    "SPI": "Serial Peripheral Interface: a simple four-wire bus; the host talks to PEMU over it.",
    "SRAM": "Static RAM: on-chip memory blocks; PEMU has four.",
    "DRC": "Design rule check: the layout obeys the factory's geometry rules.",
    "LVS": "Layout versus schematic: the drawn layout is the intended circuit.",
    "GDS": "The file format of a finished chip layout.",
}


def glossary_html():
    items = "".join(f'<dt>{html.escape(k)}</dt><dd>{html.escape(v)}</dd>' for k, v in GLOSSARY.items())
    return f'<h2 id="glossary">Glossary</h2><dl class="glossary">{items}</dl>'


GLOSS_JS = r"""
(function () {
  var main = document.getElementById("content"); if (!main || typeof GLOSS !== "object") return;
  var done = {}, terms = Object.keys(GLOSS).sort(function (a, b) { return b.length - a.length; });
  var re = new RegExp("(^|[^\w-])(" + terms.map(function (t) { return t.replace(/[-]/g, "\-"); }).join("|") + ")(?![\w-])");
  var skip = /^(A|CODE|PRE|H1|H2|H3|H4|SVG|ABBR|DT|DD|BUTTON|SCRIPT|STYLE|TH|VIDEO)$/;
  var walker = document.createTreeWalker(main, NodeFilter.SHOW_TEXT, { acceptNode: function (n) {
    for (var e = n.parentNode; e && e !== main; e = e.parentNode) {
      if (skip.test(e.nodeName.toUpperCase()) || (e.classList && e.classList.contains("glossary"))) return NodeFilter.FILTER_REJECT;
    }
    return NodeFilter.FILTER_ACCEPT; } });
  var nodes = []; while (walker.nextNode()) nodes.push(walker.currentNode);
  nodes.forEach(function (n) {
    var m = re.exec(n.nodeValue);
    while (m && done[m[2]]) {   // later uses of a term already marked: look further on
      var off = m.index + m[0].length, m2 = re.exec(n.nodeValue.slice(off));
      m = m2 ? { index: off + m2.index, 0: m2[0], 1: m2[1], 2: m2[2] } : null;
    }
    if (!m) return;
    var t = m[2], at = m.index + m[1].length;
    var rest = n.splitText(at); rest.nodeValue = rest.nodeValue.slice(t.length);
    var ab = document.createElement("abbr"); ab.className = "gl"; ab.tabIndex = 0; ab.textContent = t;
    var tip = document.createElement("span"); tip.className = "gl-d"; tip.setAttribute("role", "tooltip");
    tip.textContent = GLOSS[t]; ab.appendChild(tip);
    n.parentNode.insertBefore(ab, rest); done[t] = 1;
  });
  document.addEventListener("click", function (e) {
    var ab = e.target.closest && e.target.closest("abbr.gl");
    document.querySelectorAll("abbr.gl.open").forEach(function (o) { if (o !== ab) o.classList.remove("open"); });
    if (ab) ab.classList.toggle("open");
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") document.querySelectorAll("abbr.gl.open").forEach(function (o) { o.classList.remove("open"); });
  });
})();
"""

# The standalone pages: (path in the site, what to do with their own menu).
# Their own "Site" menu (or the empty <header id="site-nav"> slot) and
# footer give way to the site's; the playground keeps a page-local link.
TOOLS = {
    "playground/index.html": '<nav aria-label="On this page"><a href="#how">How it works</a></nav>',
    "xray-explorer/index.html": "",
    "midi/index.html": "",
}
# Per page: CSS so the menu fits the page's own layout (the playground's
# body has side padding; the menu still runs edge to edge).
TOOL_CSS = {
    "playground/index.html": """
body > nav.sitenav { margin-left:calc(-1 * max(17px, env(safe-area-inset-left, 0px)));
  margin-right:calc(-1 * max(17px, env(safe-area-inset-right, 0px))); }
body > footer.sitefoot { margin-top:34px; }
""",
}


def skin(text, here, viewer, own_nav=""):
    """Give a standalone page the site's menu and footer."""
    up = "../" * here.count("/")
    text = re.sub(r'<nav aria-label="Site">.*?</nav>', lambda _: own_nav, text, count=1, flags=re.S)
    text = re.sub(r'<header id="site-nav">\s*</header>', "", text, count=1)
    # an older unlabelled menu right after <body>
    text = re.sub(r'(<body[^>]*>\s*)<nav>(?:(?!</nav>).)*?class="brand".*?</nav>', r"\1", text,
                  count=1, flags=re.S)
    text = re.sub(r"<footer>.*?</footer>", "", text, count=1, flags=re.S)
    assert "</head>" in text and "<body" in text and "</body>" in text, here
    head = ""
    if "Archivo+Narrow" not in text:
        head += f'<link rel="stylesheet" href="{FONTS}">\n'
    head += f"<style>{SITE_CSS}{TOOL_CSS.get(here, '')}</style>\n"
    text = text.replace("</head>", head + "</head>", 1)
    text = re.sub(r"(<body[^>]*>)", lambda m: m.group(1) + "\n" + nav(here, viewer, up), text, count=1)
    i = text.rindex("</body>")
    return text[:i] + footer(up) + "\n" + text[i:]


VIEWER_CSS = """
html, body { height:100%; }
body.viewer { display:flex; flex-direction:column; min-height:100vh; min-height:100dvh; }
.vbar { max-width:1083px; width:100%; margin:0 auto; padding:8.5px 17px; display:flex; flex-wrap:wrap;
  gap:4px 17px; align-items:baseline; font-family:var(--font-sans); font-size:14.875px; line-height:24.5px; }
.vbar h1 { font-size:1.1rem; margin:0; letter-spacing:0; }
.vbar .sp { flex:1; }
.vframe { flex:1 0 auto; display:flex; min-height:420px; border-top:1px solid var(--rule); }
.vframe iframe { flex:1; width:100%; border:0; display:block; background:#000; }
body.viewer footer.sitefoot { width:100%; padding-bottom:17px; }
"""


def viewer_page(viewer):
    """The 3D viewer inside the site: Tiny Tapeout's viewer in a frame
    under the menu, with a link to open it on its own."""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PEMU in 3D</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="{FONTS}">
<style>{CSS}{SITE_CSS}{VIEWER_CSS}</style></head>
<body class="viewer"><a class="skip" href="#content">Skip to the viewer</a>{nav("viewer.html", viewer)}
<div class="vbar"><h1>PEMU's layout in 3D</h1><span>Tiny Tapeout's viewer: drag to turn, scroll to zoom.</span>
<span class="sp"></span><a id="full" href="#">Open full screen ↗</a><a href="tinytapeout.gds">GDS</a></div>
<main id="content" class="vframe"><iframe id="v" title="PEMU's layout in Tiny Tapeout's 3D viewer"
allow="fullscreen" allowfullscreen></iframe></main>
<script>
var oas = new URL("tinytapeout.oas", location.href).href;
var url = "https://gds-viewer.tinytapeout.com/?pdk={PDK}&model=" + encodeURIComponent(oas);
document.getElementById("v").src = url;
document.getElementById("full").href = url;
</script>
{footer()}</body></html>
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

    hub = ["# Reference\n\n*Every topic in about two minutes: the short version of each page, "
           "with its main picture or demo. Open the full page for the details.*\n"]
    for src, dst, _ in PAGES + [("reference.md", "reference.html", "Reference")]:
        if src == "reference.md":
            text = "\n".join(hub)
        else:
            text = fix_links((DOCS / src).read_text(), src)
        if dst in REF_PAGES:
            g = INFO_GLANCE.split("## At a glance\n", 1)[1] if src == "info.md" else \
                (re.search(r"^## At a glance\n(.*?)(?=^## |\Z)", text, re.S | re.M) or [None, ""])[1]
            g = re.sub(r"^- Type in the box below.*\n", "", g, flags=re.M)
            g = g.replace("The Tiny Tapeout datasheet text follows.", "").replace("The full specification follows.", "")
            name = dict((p, n) for _, p, n in PAGES)[dst]
            hub.append(f"## {name}\n\n{g.strip()}\n\n[Full page: {name} →]({dst})\n")
            if dst == "ai-usage.html":
                hub.append("## MIDI to PEMU\n\n- Turn a MIDI file into what PEMU plays, and hear it the way the "
                           "chip's pins would play it, with a piano roll and a scope on the pins.\n- Everything "
                           "runs in your browser; the file is never uploaded.\n\n"
                           "[Open MIDI to PEMU →](midi/index.html)\n")
        if src == "info.md":   # Tiny Tapeout builds its datasheet from info.md: the glance is site-only
            i = text.index("\n## ")
            text = text[:i] + "\n" + INFO_GLANCE + text[i:]
        md = markdown.Markdown(extensions=["tables", "fenced_code", "toc", "sane_lists"])
        body = md.convert(text)
        body = re.sub(r"<!-- VIDEO.*?-->", lambda _: video_embed(), body)
        body = re.sub(r'<img alt="([^"]*)" src="(figures/[^"]+\.svg)" ?/?>', inline_svg, body)
        body = re.sub(r'<img alt="([^"]*)" src="media/clips/([\w-]+)\.gif" ?/?>', clip, body)
        body = body.replace("<p><!-- START --></p>", start_row(dst)).replace("<!-- START -->", start_row(dst))
        # a paragraph that is all italics is a caption or a standfirst
        body = re.sub(r'<p><em>((?:(?!</em>).)*)</em></p>', r'<p class="caption"><em>\1</em></p>',
                      body, flags=re.S)
        m = re.search(r"^#\s+(.+)$", text, re.M)
        title = re.sub(r"[`*]", "", m.group(1)) if m else "PEMU"
        if dst in ("index.html", "judges.html", "reference.html"):
            body += glossary_html()
        if dst in REF_PAGES:
            body = fold(body, dst)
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
    (out / "media" / "clips").mkdir(parents=True)
    for built in out.glob("*.html"):                   # the clips the pages show
        for name in set(re.findall(r'media/clips/([\w.-]+)', built.read_text())):
            if (CLIPS / name).exists():
                shutil.copy(CLIPS / name, out / "media" / "clips" / name)
    shutil.copytree(DOCS / "media" / "render", out / "media" / "render",   # the 3D layout stills
                    ignore=shutil.ignore_patterns("*.png"))
    shutil.copytree(DOCS / "xray-explorer", out / "xray-explorer",
                    ignore=shutil.ignore_patterns("check*.js"))
    if viewer:
        (out / "viewer.html").write_text(viewer_page(viewer))
    for here, own_nav in TOOLS.items():               # one site: the tools get the menu too
        f = out / here
        f.write_text(skin(f.read_text(), here, viewer, own_nav))
    for name in ("og.jpg", "favicon.svg", "favicon-32.png", "apple-touch-icon.png"):
        shutil.copy(DOCS / "site" / name, out / name)
    (out / ".nojekyll").write_text("")
    print("site in", out, "with 3D viewer" if viewer else "")


if __name__ == "__main__":
    main(*sys.argv[1:3])
