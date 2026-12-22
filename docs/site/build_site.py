"""Build the static Pages artifact: python3 docs/site/build_site.py OUTPUT [VIEWER].

--update-summary is disabled: the write-up keeps its own draw summary.
Needs Python-Markdown. All pages and figures build offline. A GDS artifact from
the Pages workflow optionally supplies the layout viewer and downloads.
"""
import html
import json
import posixpath
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import urlsplit

import markdown

from manuals import manuals
from front import chapter, demos_page, doc, judges_page, landing, results_page, stack_table, stat, verification_page, writeup_page
from extras import ASSETS as EXTRA_ASSETS
from tour import ASSETS as TOUR_ASSETS, tour_page
from art import ASSETS as ART_ASSETS, art_page
from components import DOCS, REPO, REV, ROOT, area, maple_figure, source_revision, sync_summary, uart_figure
from sitenums import DESCRIPTION, LANDING_DESC, LANDING_WHAT, N, STORY_CONDITION, STORY_SENTENCE, TIMING_CLAIM, run, t
from board import bridge_chart, reflex_chart
from bench import bench_page
import vapor

sys.path.insert(0, str(DOCS / "playground"))
import verify_bundle  # noqa: E402  (docs/playground/verify_bundle.py)

HERE = DOCS / "site"
SITE = "https://jeddfadhley.github.io/protocol-emulator-asic/"
DESC = LANDING_DESC   # the fallback is one sentence; every main page passes its own (review fixes, 11 Dec)
TOOLS = ["playground", "xray-explorer"]   # X-ray explorer back (owner, 18 Dec)
# Cut from the site (owner, 9 Dec): recogniser, instruments, separate MIDI page.
# Their old URLs redirect so outside links keep working. The judges page now lives in the write-up.
RETIRED = {
    "extras.html": ("Demos", "demos.html"),
    "band.html": ("Audio", "listen.html"), "instruments.html": ("Reference", "reference.html"),
    "midi/index.html": ("Audio", "../listen.html"),
    # Thin stubs that only linked to GitHub (cut list D, 9 Dec): the full manuals are on GitHub.
    "ethernet.html": ("Ethernet firmware", f"{REPO}/blob/main/docs/ethernet.md"),
    "fpga.html": ("FPGA setup", f"{REPO}/blob/main/docs/fpga.md"),
}
REFERENCE = {
    "isa": "Instruction set and registers", "programming": "Assembly programming",
    "new-protocols": "Firmware protocol catalogue", "verification": "Verification",
    "info": "Datasheet and pinout",
    "ai-usage": "How AI was used",
}
# Site sections in reading order. Each page belongs to one; the header names it and marks it current.
SECTIONS = [("judges.html", "Why"), ("writeup.html", "Write-up"), ("verification.html", "Verification"), ("results.html", "Results"),
            ("demos.html", "Demos"), ("tour.html", "Tour"), ("playground/index.html", "Playground"), ("reference.html", "Reference")]
SECTION_OF = {"power.html": "reference.html", "art.html": "reference.html", "bench.html": "results.html", "listen.html": "demos.html", "viewer.html": "tour.html",
              **{f"{name}.html": "reference.html" for name in REFERENCE if name != "verification"}}
LOCAL_PAGES = {f"{name}.md": f"{name}.html" for name in ("isa", "programming", "new-protocols", "info", "ai-usage", "listen", "power", "judges")}


# Paints the page-transition band (transition.css): each navigation picks one family of adjacent
# vaporwave colours and scatters its blocks left to right along that gradient.
VT_JS = '<script>addEventListener("pagereveal",e=>{if(!e.viewTransition||matchMedia("(prefers-reduced-motion:reduce)").matches)return;let F=[["#FF00FF","#FF00AA","#550055","#000055"],["#550055","#000055","#55FFFF"],["#FF00AA","#FF0055","#FF9A3C","#FFE45C"],["#55FFFF","#000055","#550055"]],c=F[Math.random()*4|0],n=c.length,s="";for(let y=0;y<12;y++)for(let x=0;x<22;x++)s+=`<rect x=\'${x}\' y=\'${y}\' width=\'1\' height=\'1\' fill=\'${c[Math.min(n-1,Math.max(0,(x*n/22|0)+(Math.random()*3|0)-1))]}\'/>`;document.documentElement.style.setProperty("--vt-band",`url("data:image/svg+xml,${encodeURIComponent(`<svg xmlns=\'http://www.w3.org/2000/svg\' viewBox=\'0 0 22 12\' preserveAspectRatio=\'none\' shape-rendering=\'crispEdges\'>${s}</svg>`)}")`)})</script>'


def nav(up="", current=""):
    section = SECTION_OF.get(current, current)
    # Pages outside the top bar name themselves.
    here = {"power.html": "Reference / Power", "art.html": "Reference / Renders"}.get(current, dict(SECTIONS).get(section, ""))
    links = "".join(f'<a href="{up}{url}"' + (' aria-current="page"' if url == current else
                                             ' aria-current="true"' if url == section else '') + f'>{label}</a>'
                    for url, label in SECTIONS) + f'<a href="{REPO}">GitHub</a>'
    return (f'<script defer src="{up}nav.js"></script><header class="mast"><div class="inner"><a class="wordmark" href="{up}index.html" aria-label="Chronium home">'
            f'<img src="{up}brand/mark.svg" width="28" height="28" alt=""><span class="pix">Chronium</span></a>'
            + (f'<span class="here"><span aria-hidden="true">/</span> {here}</span>' if here else '')
            + f'<nav class="links" aria-label="Site">{links}</nav>'
            f'<details class="menu"><summary>Menu</summary><nav aria-label="Site menu">{links}</nav></details></div></header>')


def footer(up=""):
    links = "".join(f'<a href="{up}{url}">{label}</a>' for url, label in SECTIONS)
    return (f'<footer class="foot"><div class="inner"><a class="brandmark" href="{up}index.html">'
            f'<img src="{up}brand/mark.svg" width="40" height="40" alt=""><b>Chronium</b></a>{links}'
            f'<a href="{REPO}">GitHub</a><a href="{up}art.html">Renders</a></div></footer>')


def page(title, body, path, scripts=(), description=DESC, styles=(), base=""):
    body, decorated = vapor.decorate(body, path)
    if decorated:
        styles = [*styles, "vapor.css"]
        scripts = [*scripts, "vapor.js"]     # close-button easter egg (owner restored it, 11 Dec): click-only, in-page dialog
    tags = "".join(f'<script defer src="{s}"></script>' for s in scripts)
    tags += "".join(f'<link rel="stylesheet" href="{s}">' for s in styles)
    title = html.escape(rename(title))
    description = html.escape(description, quote=True)
    canonical = "" if base else f'<link rel="canonical" href="{SITE}{path}">'
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">{base}<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title><meta name="description" content="{description}"><meta name="theme-color" content="#100D12">
<meta property="og:type" content="website"><meta property="og:title" content="{title}">
<meta property="og:description" content="{description}"><meta property="og:url" content="{SITE}{path}">
<meta property="og:image" content="{SITE}og-keepstime.jpg"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">
<meta property="og:image:alt" content="CHRONIUM beside a pixel-art VGA scene from the chip: a car on a road toward a striped sun"><meta property="og:site_name" content="Chronium">{canonical}
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{title}"><meta name="twitter:image" content="{SITE}og-keepstime.jpg">
<meta name="twitter:description" content="{description}"><link rel="icon" href="favicon.ico" sizes="16x16 32x32 48x48">
<link rel="icon" href="favicon.svg" type="image/svg+xml"><link rel="apple-touch-icon" href="apple-touch-icon.png">
<link rel="preload" href="fonts/chronium-pixel.ttf" as="font" type="font/ttf" crossorigin><link rel="stylesheet" href="report.css"><link rel="stylesheet" href="transition.css">{VT_JS}{tags}</head>
<body class="report"><a class="skiplink" href="#content">Skip to content</a>{nav(current=path)}
<main id="content">{strip_comments(rename(body))}</main>{footer()}</body></html>"""


NAME = [(re.compile(r"\bPEMU v5[’']s\b"), "Chronium’s"), (re.compile(r"\bPEMU v5\b"), "Chronium"),
        (re.compile(r"\bPEMU(?![_.\w])"), "Chronium")]
VISIBLE_ATTR = re.compile(r'((?:alt|title|aria-label|placeholder|value)=")([^"]*)(")')


def rename_text(text):
    for pattern, name in NAME:
        text = pattern.sub(name, text)
    return text


def rename(markup):
    """Use the public name in visible prose and visible attributes. Code, preformatted text, scripts, styles,
    URLs and identifiers are left alone."""
    out, skip = [], 0
    for part in re.split(r"(<[^>]+>)", markup):
        if part.startswith("<"):
            tag = re.match(r"</?(\w+)", part)
            if tag and tag[1] in ("code", "pre", "script", "style", "textarea"):
                skip += -1 if part.startswith("</") else 1
            elif not skip:
                part = VISIBLE_ATTR.sub(lambda m: m[1] + rename_text(m[2]) + m[3], part)
            out.append(part)
        elif skip:
            out.append(part)
        else:
            out.append(rename_text(part))
    return "".join(out)


MISSING = []
# Sections the short on-site manuals carry; other sections link to the full manual on GitHub.
ON_SITE_ANCHORS = {"isa.md": {"overview", "2-engines", "3-instruction-encoding", "23-crc-unit", "4-host-interface"},
                   "programming.md": {"assembler", "worked-example-uart-transmitter", "host-side"},
                   # 18 Dec write-up: these short pages carry no heading ids, so a section link goes to GitHub.
                   "new-protocols.md": {"every-program-with-its-size"}, "info.md": set(), "ai-usage.md": set()}


def strip_comments(markup):
    """Internal notes in HTML comments (LOCK: ...) must not be published."""
    return re.sub(r"<!--.*?-->", "", markup, flags=re.S)


def render_md(text, local_links=None):
    body = markdown.markdown(text, extensions=["tables", "fenced_code"])
    body = body.replace("<table>", '<div class="tw"><table>').replace("</table>", "</table></div>")
    def evidence(m):
        url = html.unescape(m[1])
        if urlsplit(url).scheme or url.startswith("#"):
            return m[0]
        path, separator, fragment = url.partition("#")
        if local_links and url in local_links:   # a section that has another name on the site
            return f'href="{html.escape(local_links[url])}"'
        if local_links and path in local_links and (not fragment or fragment in ON_SITE_ANCHORS.get(path, {fragment})):
            return f'href="{html.escape(local_links[path] + separator + fragment)}"'
        rel = posixpath.normpath(posixpath.join("docs", url))
        if (ROOT / rel.split("#")[0]).is_dir():
            return f'href="{REPO}/tree/{source_revision(rel)}/{html.escape(rel)}"'
        if not (ROOT / rel.split("#")[0]).is_file():
            MISSING.append(rel)
        return f'href="{REPO}/blob/{source_revision(rel)}/{html.escape(rel)}"'
    return rename(sized_images(re.sub(r'href="([^"]+)"', evidence, body)))


# docs/judges.md on the site: the write-up, the manuals and three Verification sections are site pages; the rest is GitHub.
JUDGES_LINKS = {**LOCAL_PAGES, "writeup.md": "writeup.html",
                "verification.md#1-verification-matrix": "verification.html#evidence",
                "verification.md#2-the-timing-guarantee-step-by-step": "verification.html#timing-proof",
                "verification.md#4-known-limits": "verification.html#limits"}


def judges_render(text):
    return render_md(text, JUDGES_LINKS)


def image_size(path):
    """Intrinsic size of a local SVG or PNG, so the browser can reserve its box before it loads."""
    if path.suffix == ".svg":
        found = re.search(r'<svg[^>]*?\swidth="(\d+)"[^>]*?\sheight="(\d+)"', path.read_text()[:2000])
        return found and found.groups()
    if path.suffix == ".png":
        head = path.read_bytes()[:24]
        return str(int.from_bytes(head[16:20], "big")), str(int.from_bytes(head[20:24], "big"))
    return None


def sized_images(body):
    """Width and height on local markdown pictures (no layout shift), and a WebP copy where one sits next to the file.
    The write-up's loop poster is left alone: writeup_page swaps it for the video."""
    def one(m):
        tag, src = m[0], m[1]
        if "pixel-loop" in src or urlsplit(src).scheme or (DOCS / src).suffix not in (".svg", ".png"):
            return tag
        size = (DOCS / src).is_file() and image_size(DOCS / src)
        if not size:
            return tag
        tag = re.sub(r"\s*/?>$", f' width="{size[0]}" height="{size[1]}" class="sized" decoding="async">', tag)
        webp = (DOCS / src).with_suffix(".webp")
        if webp.is_file():
            tag = f'<picture><source srcset="{html.escape(src[:-4])}.webp" type="image/webp">{tag}</picture>'
        return tag
    return re.sub(r'<img [^>]*?src="([^"]+)"[^>]*>', one, body)


def report(src, components, front=False, local_links=None):
    text = src.read_text()
    sections = re.split(r"^## (.+)$", sync_summary(text) if front else text, flags=re.M)
    first = render_md(sections[0], local_links)
    if front:
        title, playground_text = sections[1:3]
        body = (f'<div class="hero"><header class="hero-text">{first}</header>'
                f'<section class="hero-bench" id="serial-playground"><h2>{html.escape(title)}</h2>'
                f'{render_md(playground_text)}</section></div>')
        sections = sections[2:]
    else:
        body = f'<header class="extra-title">{first}</header>'
    for title, contents in zip(sections[1::2], sections[2::2]):
        anchor = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
        body += (f'<section class="chapter" id="{anchor}"><h2 class="chapter-head">{html.escape(title)}</h2>'
                 f'<div class="body">{render_md(contents, local_links)}</div></section>')
    for name, markup in components.items():
        marker = f"<!-- {name} -->"
        if body.count(marker) != 1:
            raise ValueError(f"Expected one {marker} in {src.name}")
        body = body.replace(marker, markup)
    return body


REFERENCE_NOTES = {
    "isa": "Engines, registers, instruction encoding and timing rules.",
    "programming": "The assembler, a worked UART transmitter and the host side.",
    "new-protocols": "Every shipped program with its size in instruction words.",
    "verification": "Formal proofs, random tests, outside tests and their records.",
    "info": "Pin assignments for the Tiny Tapeout tile.",
    "ai-usage": "How AI tools were used and what checked their work.",
}


# The Shuttle story that will open the video, with its sources. Facts: Garman 1981 (read from the scan), NASA for the name and date.
SHUTTLE_NOTE = (
    '<section id="sts-1" style="margin-top:56px"><h2 style="margin-bottom:16px">A timing bug on the Space Shuttle</h2>'
    '<p>On 10 April 1981, the first Space Shuttle launch was called off because of a timing bug. John Garman, who worked on '
    'the Shuttle’s software at NASA, <a href="https://doi.org/10.1145/1005928.1005929">explained what went wrong</a>. It shows how timing can hide in code that nobody connects with it.</p>'
    '<p>The Shuttle had four main computers and a backup. About a year earlier, a delay in the code that set up the data '
    'buses had been made slightly longer. That left a 1-in-67 chance of trouble when the first computer was switched on. '
    'It could think its start time had already passed, and wait one extra cycle.</p>'
    '<p>That’s what happened, so nearly every job ran one cycle late. A few stayed on time, including a check for commands '
    'from Mission Control. Twenty minutes before launch, astronauts and technicians started the backup. Those on-time '
    'messages looked early to it, so it stopped listening to the buses that carried them.</p>'
    '<p>Switching the computers off and on cleared the fault. Two days later, '
    '<a href="https://www.nasa.gov/mission/sts-1/"><em>Columbia</em> flew</a>.</p>'
    '<p>Garman asked: “what does a constant in a bus initialization routine have to do with the calculation of start time in '
    'the first GPC?” A GPC is one of the Shuttle’s computers. The link to Chronium is mine, not his: I wanted timing you can read in the program.</p>'
    '<p>Source: J. R. Garman, “The ‘Bug’ Heard ’Round the World”, <em>ACM SIGSOFT Software Engineering Notes</em>, '
    'vol. 6, no. 5, October 1981, pages 3 to 10.</p></section>')


def reference(viewer):
    # Verification is in the header nav, so it gets no card.
    cards = [(f"{name}.html", title, REFERENCE_NOTES[name]) for name, title in REFERENCE.items() if name != "verification"]
    cards.append(("power.html", "Power estimate", "About 13 mW at 50 MHz from gate-level simulation; an estimate, not a measurement."))
    if viewer:
        cards.append(("viewer.html", "Routed layout in 3D", "The routed tile in Tiny Tapeout’s 3D viewer, with GDS and OASIS."))
    cards.append(("art.html", "Chip renders", "Vaporwave and CRT scenes rendered in Blender from the real die layout. Just for fun."))
    tools = [("playground/index.html", "Assembly playground", "Edit and run engine programs in the browser model."),
             ("listen.html", "Audio", "The three engines play Smooth Grooves, with the piano roll and pin scope.")]
    def grid(items):
        return '<div class="ref-grid">' + "".join(
            f'<article class="ref-card"><h3><a href="{url}">{html.escape(title)}</a></h3><p>{html.escape(note)}</p>'
            f'<a class="go" href="{url}">Open</a></article>' for url, title, note in items) + '</div>'
    # One card grid first (manuals and browser tools together); details below. Same doc layout as the other inner pages.
    return ('<div class="doc wide"><div class="doc-main"><header class="doc-head"><h1>Reference</h1>'
            '<p class="lead">Manuals, records and tools.</p></header>'
            + grid(cards)  # playground and audio are in the header nav and on Demos
            + SHUTTLE_NOTE
            + '<span id="layout-renders"></span><span id="design-documents"></span><span id="browser-tools"></span></div></div>')


def hardware_and_area(viewer):
    """Short hardware summary with the area chart. Numbers come from sitenums.py."""
    text = ("The host loads three engines over SPI. Each has 512 words of instruction memory, a CRC unit (up to 32-bit) "
            "and a receive line decoder. All three share a 1,024-word packet RAM with DMA and a multiply-accumulate unit. "
            "The engines drive seven output pins and eight bidirectional pins. "
            "[Architecture](isa.md) · [Pin assignments](../info.yaml)")
    signoff = (f'<p>The routed layout ({t("tile")}) passes the template STA at {t("signoff-clock")} (generic I/O constraints, one RC corner) with '
               f'{t("signoff-slack")} setup margin at the slow corner. {TIMING_CLAIM} Firmware and documents assume {t("run-clock")}. <a href="verification.html#limits">Limits above {t("run-clock")}</a> '
               f'{run("signoff-run", "Sign-off run")} · {run("sdc-run", "Constraints run")}</p>')
    return render_md(text, LOCAL_PAGES) + signoff + area(viewer)


def sections_of_writeup():
    parts = re.split(r"^## (.+)$", (DOCS / "writeup.md").read_text(), flags=re.M)
    return dict(zip(parts[1::2], parts[2::2]))


def redirect(title, url, up=""):
    # Preserve incoming section links when the destination is a complete manual.
    script = "" if "#" in url else f'<script>location.replace({json.dumps(url)}+location.hash)</script>'
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{title}</title>{script}'
            f'<meta name="viewport" content="width=device-width, initial-scale=1"><link rel="stylesheet" href="{up}report.css">'
            f'<meta http-equiv="refresh" content="0;url={url}"></head><body>{nav(up)}<main class="report"><p><a href="{url}">{title}</a></p></main></body></html>')


def layout(out, directory):
    if not directory:
        return False
    for stem in ("tinytapeout", "tt_um_jeddfadhley_protocol_emu"):
        if all((directory / f"{stem}.{ext}").is_file() for ext in ("gds", "oas")):
            break
    else:
        return False
    for ext in ("gds", "oas"):
        shutil.copyfile(directory / f"{stem}.{ext}", out / f"tinytapeout.{ext}")
    still = "media/render/pemu-v5-pixel-exploded-hero-1920.png"
    if (directory / "gds_render.png").is_file():
        still = "gds_render.png"
        shutil.copyfile(directory / still, out / still)
    body = ('<header class="extra-title"><h1>Routed layout</h1></header><p>'
            '<a href="tinytapeout.gds">GDS</a> · <a href="tinytapeout.oas">OASIS</a> · '
            f'<a href="{still}">Full-size render</a></p>'
            f'<a id="layout-still" href="{still}"><img style="width:100%" src="media/render/pemu-v5-pixel-exploded-hero-1920.png" alt="Exploded view of the Chronium layout"></a>'
            '<iframe id="layout-frame" hidden title="Tiny Tapeout 3D layout viewer" style="width:100%;height:72vh;border:0" allowfullscreen></iframe>'
            '<script>if(location.protocol==="https:"||location.protocol==="http:"){'
            'const frame=document.getElementById("layout-frame");'
            'frame.src="https://gds-viewer.tinytapeout.com/?pdk=ihp-sg13cmos5l&model="+'
            'encodeURIComponent(new URL("tinytapeout.oas",location.href).href);'
            'frame.hidden=false;document.getElementById("layout-still").hidden=true}</script>')
    (out / "viewer.html").write_text(page("Chronium layout", body, "viewer.html"))
    return True


def publish_tools(out):
    for tool in TOOLS:
        dest = out / tool
        shutil.copytree(DOCS / tool, dest, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("*.py", "__pycache__", "check*.js", "template.html", "verify-worker.js"))
        path = dest / "index.html"
        text = path.read_text()
        if tool == "playground":
            # "Verify with the real model": the worker and this commit's Python model, under playground/verify/
            v = verify_bundle.bundle(str(dest))
            text = text.replace('data-worker="verify/verify-worker.js" data-zip="verify/model.zip" data-rev=""',
                                f'data-worker="verify/verify-worker.js?v={v["worker"]}" data-zip="verify/model.zip?v={v["zip"]}" data-rev="{v["rev"]}"', 1)
            # The playground's web-embeddable template contains its own header.
            fallback = ('<noscript><style>.examples,.intro,.bench,.tour{display:none!important}</style>'
                        '<h2>Recorded UART transmission</h2><p>Two bytes sent with the same UART program.</p>'
                        '<a href="../figures/uart-comparison.svg">' + uart_figure() + '</a>'
                        '<p><a href="../media/clips/playground-uart.mp4">Watch the assembly editor run</a></p></noscript>')
            text = text.replace('<aside class="tour"', fallback + '<aside class="tour"', 1)
        text = re.sub(r'<nav aria-label="Site">.*?</nav>|<header id="site-nav">\s*</header>', "", text, count=1, flags=re.S)
        text = re.sub(r"<footer>.*?</footer>", "", text, count=1, flags=re.S)
        text = re.sub(r'<link[^>]+href="https://fonts\.(?:googleapis|gstatic)\.com[^>]*>\s*', "", text)
        title = re.search(r"<title>(.*?)</title>", text, re.S)[1]
        found = re.search(r'<meta name="description" content="([^"]*)"', text)
        desc = found[1] if found else DESC
        social = (f'<meta property="og:type" content="website"><meta property="og:title" content="{title}">'
                  f'<meta property="og:description" content="{desc}"><meta property="og:url" content="{SITE}{tool}/index.html">'
                  f'<meta property="og:image" content="{SITE}og-keepstime.jpg"><meta property="og:image:width" content="1200">'
                  f'<meta property="og:image:height" content="630"><meta property="og:site_name" content="Chronium">'
                  f'<link rel="canonical" href="{SITE}{tool}/index.html"><meta name="twitter:card" content="summary_large_image">'
                  '<link rel="icon" href="../favicon.ico" sizes="16x16 32x32 48x48"><link rel="icon" href="../favicon.svg" type="image/svg+xml">'
                  '<link rel="apple-touch-icon" href="../apple-touch-icon.png">')
        text = text.replace("</head>", social + '<link rel="stylesheet" href="../report.css"><link rel="stylesheet" href="../transition.css">' + VT_JS + '</head>', 1)
        text = text.replace("<body>", "<body>" + nav("../", f"{tool}/index.html"), 1)
        text = text.replace('<div class="wrap">', '<div class="wrap" role="main" id="content">', 1)
        text = text.replace("<body>", '<body><a class="skiplink" href="#content">Skip to content</a>', 1)
        path.write_text(text.replace("</body>", footer("../") + "</body>", 1))


def bust_cache(out):
    """GitHub Pages caches files for 10 minutes, so a reader can get new HTML with old CSS/JS. Tag each local
    stylesheet and script link with a short hash of its contents so a changed file is always fetched fresh."""
    import hashlib, re
    for page in out.rglob("*.html"):
        html = page.read_text(encoding="utf-8")
        def tag(m):
            ref = m.group(2)
            if "://" in ref or "?" in ref:
                return m.group(0)
            f = (page.parent / ref).resolve()
            if not f.is_file():
                return m.group(0)
            return f'{m.group(1)}="{ref}?v={hashlib.sha256(f.read_bytes()).hexdigest()[:8]}"'
        new = re.sub(r'(href|src)="([^"#]+\.(?:css|js))"', tag, html)
        if new != html:
            page.write_text(new, encoding="utf-8")


def main(output, viewer_dir=None):
    out = Path(output)
    if out.exists():
        shutil.rmtree(out)  # The output directory is the complete Pages artifact.
    out.mkdir(parents=True)
    viewer = layout(out, Path(viewer_dir) if viewer_dir else None)
    if not viewer:
        (out / "viewer.html").write_text(redirect("Layout tour", "tour.html"))
    assets = ["figures/v5-area.svg", "figures/v5-area.json", "figures/measure_v5_area.py",
              "figures/v5-block-diagram.svg", "figures/v5-band.svg", "figures/wu-claim-dark.svg", "figures/wu-claim-hero.svg", "figures/wu-ladder.svg", "figures/v5-who-did-what.svg", "figures/v5-verification-layers.svg", "figures/wu-blind-flow-r5.svg", "figures/wu-round5-68.svg",
              "media/clips/playground-uart.mp4", "media/print/lab-checklist.pdf", *EXTRA_ASSETS, *TOUR_ASSETS, *ART_ASSETS,
              "media/render/pemu-v5-pixel-exploded-hero-1280.png", "media/render/pemu-v5-pixel-exploded-hero-1920.png",
              "media/render/pemu-v5-pixel-loop-1280.webm", "media/render/pemu-v5-pixel-loop-1280.mp4",
              "media/render/pemu-v5-pixel-loop-1280-poster.png",
              "media/render/pemu-v5-pixel-spin-960.webm", "media/render/pemu-v5-pixel-spin-960.mp4",
              "media/render/pemu-v5-pixel-spin-960-poster.png"]
    # Every local picture the write-up and the datasheet show (wu-*.svg figures, the VGA frame, the layout render, the pinout).
    for pic in re.findall(r"!\[[^\]]*\]\(([^)\s:]+)\)", (DOCS / "writeup.md").read_text() + (DOCS / "info.md").read_text() + (DOCS / "judges.md").read_text()):
        if pic not in assets:
            assets.append(pic)
    # Scope figures of 10 Dec (write-up and Verification), each with its phone drawing, and the reflex chart's phone drawing.
    for pic in sorted(p.relative_to(DOCS).as_posix() for p in [*(DOCS / "figures").glob("scope-*.svg"), DOCS / "figures/wu-board-reflex-phone.svg", DOCS / "figures/wu-nine-real-phone.svg", DOCS / "figures/wu-pico-phone.svg", DOCS / "figures/wu-round5-68-phone.svg",
                                                                 DOCS / "figures/v5-block-diagram-phone.svg"]):
        if pic not in assets:
            assets.append(pic)
    for asset in assets:
        (out / asset).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(DOCS / asset, out / asset)
        if (DOCS / asset).with_suffix(".webp").is_file() and asset.endswith((".png", ".jpg")):
            shutil.copyfile((DOCS / asset).with_suffix(".webp"), (out / asset).with_suffix(".webp"))
    # The 3D layer view (front.py chip_band): its data, its script and the vendored three.js bundle with licence and hash.
    for f in sorted((DOCS / "media/chip3d").iterdir()):
        (out / "media/chip3d").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(f, out / "media/chip3d" / f.name)
    for name in ["chip3d.js", "play.js", "play.css", "load.js", "load.css", "how/how.js", "how/how.css", "how/proof.js", "how/proof.css", "how/tool.js", "how/dial.js", "vendor/three-chip.min.js", "vendor/three-LICENSE.txt", "vendor/SHA256SUMS", "report.js", "nav.js", "report.css", "transition.css", "extras.css", "art.css", "art.js", "tour.js", "tour.css", "scrolly.js", "scrolly.css", "results.js", "results.css", "sumfigs.js", "sumfigs.css", "bench.css", "margins.js", "scrolly_branchy.pasm", "maple-frame.json", "og-keepstime.jpg", "favicon.svg",
                 "squish.css", "vapor.css", "vapor.js", *vapor.ASSETS,
                 "favicon.ico", "favicon-32.png", "apple-touch-icon.png", "fonts/chronium-pixel.ttf",
                 "brand/mark.svg", "brand/favicon-16.png"]:
        (out / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(HERE / name, out / name)
    for name in ["media/video/synthwave.mp4", "media/video/synthwave-poster.png", "media/video/title.mp4", "media/video/title-poster.png", "media/board/basys3-vga-clip.mp4",
                 "media/board/usb-keyboard-mac.mp4", "media/board/usb-keyboard-mac-poster.jpg", "media/board/midi-synth.mp4", "media/board/midi-synth-poster.jpg", "media/board/usb-keyboard-card.mp4", "media/board/usb-keyboard-card-poster.jpg",
                 "media/board/scope-grid-clip.mp4", "media/board/scope-grid-clip-poster.jpg",
                 "media/board/audio-shield-speaker.mp4", "media/board/audio-shield-speaker-poster.jpg", "media/board/band-basys3-amp.mp4", "media/board/band-basys3-amp-poster.jpg",
                 "media/board/basys3-vga-clip-poster.jpg", "media/board/basys3-vga-scene.jpg", "media/board/basys3-vga-text.jpg",
                 "media/board/basys3-vga-text.webp", "media/board/basys3-vga-text-640.webp",
                 "media/board/bench-jtag-esp32.mp4", "media/board/bench-jtag-esp32-poster.jpg", "media/board/bench-overview.jpg",
                 "media/why-video-poster.webp"]:
        (out / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(DOCS / name, out / name)
    (out / "figures/uart-comparison.svg").write_text(uart_figure())
    (out / "figures/maple-checksum.svg").write_text(maple_figure())
    (out / "figures/board-reflex.svg").write_text(reflex_chart())
    (out / "figures/board-bridge.svg").write_text(bridge_chart())
    (out / "figures/board-bridge-quad.svg").write_text(bridge_chart(compact=True))
    publish_tools(out)
    scripts = ["playground/pemu.js", "playground/data.js", "playground/play.js", "report.js"]
    (out / "index.html").write_text(page("Chronium: a programmable protocol chip that keeps time", landing(), "index.html", ["report.js"],
        description=LANDING_DESC))
    (out / "writeup.html").write_text(page("Write-up · Chronium", writeup_page((DOCS / "writeup.md").read_text(),
        lambda md: render_md(md, LOCAL_PAGES), {"area": lambda: area(viewer)}), "writeup.html", scripts + ["play.js", "scrolly.js", "margins.js", "sumfigs.js", "how/how.js", "how/proof.js", "how/tool.js", "how/dial.js"], styles=["squish.css", "how/proof.css", "scrolly.css", "sumfigs.css", "how/how.css"],
        description="How Chronium works, how its timing claim was proved and measured, what the new-protocol tests showed, and its limits."))
    (out / "verification.html").write_text(page("Verification · Chronium", verification_page(render_md), "verification.html", ["report.js", "scrolly.js", "margins.js"], styles=["scrolly.css", "sumfigs.css"],
        description="How Chronium was checked, from model to layout to an FPGA board: what each check shows and what it does not cover."))
    (out / "results.html").write_text(page("Protocol results · Chronium", results_page(), "results.html", ["report.js", "scrolly.js", "results.js", "margins.js", "sumfigs.js"], styles=["scrolly.css", "results.css", "sumfigs.css"],
        description="Fresh AI agents wrote Chronium programs for 68 published signals and 30 invented protocols. Every result, with its record."))
    (out / "bench.html").write_text(page("Real devices, 14 December · Chronium", bench_page(doc, chapter, stat), "bench.html", ["report.js", "margins.js"],
        styles=["bench.css"], description="The 14 December test matrix on the Basys 3: every row declared before it ran, every run published, FAILs included."))
    (out / "demos.html").write_text(page("Demos · Chronium", demos_page(), "demos.html",
        ["report.js", "midi/band-smooth-grooves.js", "midi/band-viz.js", "demos.js", "margins.js", "playground/pemu.js", "load.js"], styles=["load.css"],
        description="Chronium's demos: VGA video, a band on ten pins, and the FPGA board with a codec, a USB host, a scope and a network stack."))
    (out / "listen.html").write_text(page("Audio demo · Chronium", report(DOCS / "listen.md", {}), "listen.html", ["report.js"],
        description="Hear Smooth Grooves and follow the ten simulated output pins in the piano roll.", styles=["extras.css"]))
    (out / "tour.html").write_text(page("Layout tour · Chronium", tour_page(viewer), "tour.html", ["report.js", "tour.js"],
        description="Scroll through Chronium’s signed-off layout: pins, engines, memories and helpers.", styles=["tour.css"]))
    # Chip art, for fun: linked from the footer and the end of the Tour, not the top nav (art.py).
    (out / "art.html").write_text(page("Chip renders · Chronium", art_page(), "art.html", ["art.js"], styles=["art.css"],
        description="Chronium on holiday: vaporwave renders of the chip layout, made in Blender."))
    # GitHub Pages serves 404.html at the missing URL, so its relative links resolve from the site root via <base>.
    (out / "404.html").write_text(page("Page not found · Chronium", '<div class="doc"><div class="doc-main"><header class="doc-head">'
        '<h1>Page not found</h1><p class="lead">No page at this address. <a href="index.html">Home</a> · '
        '<a href="reference.html">Reference</a></p></header></div></div>', "404.html",
        base=f'<base href="{urlsplit(SITE).path}">'))
    # The headline estimate as a stat block (pixel-font number, sans words), under the page title. The font has no
    # lower case, so the unit is spelled out: "mW" would read as "MW".
    watts = stat(N["power-typ"].replace(" mW", " milliwatts"), f"estimated at 50 MHz, typical corner, from gate-level simulation of "
                 f"the routed layout: {N['power-idle']} mW idle to {N['power-eth']} mW with Ethernet loopback. Not a measurement.")
    power = report(DOCS / "power.md", {})
    power = re.sub(r"<table>.*?</table>", lambda m: stack_table(m[0]).replace("stack checks", "stack watts"),
                   power, count=1, flags=re.S)
    at = power.index("</header>")
    at = power.find('<div class="tw">', 0, at) if '<div class="tw">' in power[:at] else at  # above the table, under the lead
    power = power[:at] + watts + power[at:]
    (out / "power.html").write_text(page("Power estimate · Chronium", power, "power.html", ["report.js"],
        description="Estimated power of the Chronium tile: about 13 mW at 50 MHz, typical corner, from gate-level simulation."))
    (out / "reference.html").write_text(page("Reference · Chronium", reference(viewer), "reference.html", ["margins.js"], styles=["extras.css"],
        description="Chronium's manuals: instruction set, assembly guide, protocol catalogue, datasheet, power estimate and the AI disclosure."))
    # Submission summary: docs/judges.md, rendered whole (the URL stays judges.html). Linked from the header, the footer and the landing page.
    (out / "judges.html").write_text(page("Why Chronium? · Chronium", judges_page((DOCS / "judges.md").read_text(), judges_render), "judges.html", ["report.js", "margins.js", "sumfigs.js", "play.js", "how/proof.js"], styles=["sumfigs.css", "play.css", "how/how.css", "how/proof.css"],
        description="Send a 7 down a wire and a w arrives. Try the problem Chronium was built for, then see how the chip answers it, and where it stops."))
    for name, (title, url) in RETIRED.items():
        (out / name).parent.mkdir(parents=True, exist_ok=True)
        (out / name).write_text(redirect(title, url, "../" if "/" in name else ""))
    (out / "demos.js").write_text("PemuBand.attachAll();\n")
    for script in ["band-smooth-grooves.js", "band-viz.js"]:
        shutil.copyfile(DOCS / "midi" / script, out / "midi" / script)
    for name, body in manuals(render_md).items():
        body = body.replace('<article class="manual"', f'<article class="manual" data-full-manual="{REPO}/blob/{REV}/docs/{name}.md"')
        if name not in REFERENCE:
            continue  # retired stub (redirects to GitHub)
        (out / f"{name}.html").write_text(page(REFERENCE[name] + " · Chronium", body, f"{name}.html", ["report.js"], REFERENCE[name] + " for Chronium."))
    (out / ".nojekyll").touch()
    for rel in sorted(set(MISSING)):
        print(f"warning: linked file not in this tree: {rel}")
    bust_cache(out)
    print(f"Built {out} (3D layout {'included' if viewer else 'unavailable'})")


if __name__ == "__main__":
    if sys.argv[1:] == ["--update-summary"]:
        # Disabled: the write-up and README keep their own draw summary (components.draw_summary is older wording).
        sys.exit("--update-summary is disabled; edit the draw summary in docs/writeup.md and README.md by hand.")
    else:
        main(*sys.argv[1:3])
