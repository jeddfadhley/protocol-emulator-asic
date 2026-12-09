"""Build the static Pages artifact: python3 docs/site/build_site.py OUTPUT [VIEWER].

Use --update-summary to refresh the draw paragraph in README.md and writeup.md.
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
from front import front
from extras import ASSETS as EXTRA_ASSETS, extras
from components import (DOCS, REPO, REV, ROOT, area, draw_results,
                        maple, maple_figure, playground, source, sync_summary, uart_figure)

HERE = DOCS / "site"
SITE = "https://jeddfadhley.github.io/protocol-emulator-asic/"
DESC = ("Chronium: a programmable protocol chip whose pin timing can be calculated. "
        "Ten drawn transmitters decoded on the model and nine through SPI in full-chip simulation.")
TOOLS = ["playground", "xray-explorer", "midi"]
REFERENCE = {
    "isa": "Instruction set and registers", "programming": "Assembly programming",
    "new-protocols": "Firmware protocol catalogue", "verification": "Verification records",
    "info": "Datasheet and pinout", "ethernet": "Ethernet firmware", "fpga": "FPGA setup",
    "ai-usage": "AI-assisted development and review",
}


def nav(up="", current=""):
    links = [("playground/index.html", "Playground"), ("index.html#protocol-draw-results", "Results"),
             ("index.html#evidence", "Verification"), ("index.html#demos", "Demos"), ("reference.html", "Reference")]
    items = "".join(f'<a href="{up}{url}"' + (' aria-current="page"' if url == current else '') + f'>{label}</a>'
                    for url, label in links)
    return (f'<nav class="mast" aria-label="Site"><div class="inner"><a class="wordmark" href="{up}index.html">'
            f'<img src="{up}brand/lockup.png" width="232" height="64" alt="Chronium home"></a>{items}'
            f'<a href="{REPO}">GitHub</a></div></nav>')


def footer(up=""):
    return (f'<footer class="foot"><div class="inner"><a class="brandmark" href="{up}index.html">'
            f'<img src="{up}brand/tile-64.png" width="64" height="64" alt=""><b>Chronium</b></a>'
            f'<a href="{up}reference.html">Reference</a><a href="{up}verification.html">Verification records</a>'
            f'<a href="{up}ai-usage.html">AI use</a><a href="{up}judges.html">For judges</a>'
            f'<a href="{up}extras.html">Extras</a><a href="{REPO}">GitHub</a></div></footer>')


def page(title, body, path, scripts=(), description=DESC, styles=()):
    tags = "".join(f'<script defer src="{s}"></script>' for s in scripts)
    tags += "".join(f'<link rel="stylesheet" href="{s}">' for s in styles)
    title = html.escape(title)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title><meta name="description" content="{description}"><meta name="theme-color" content="#100D12">
<meta property="og:type" content="website"><meta property="og:title" content="{title}">
<meta property="og:description" content="{description}"><meta property="og:url" content="{SITE}{path}">
<meta property="og:image" content="{SITE}og.jpg"><meta name="twitter:card" content="summary_large_image">
<meta name="twitter:description" content="{description}"><link rel="icon" href="favicon.ico" sizes="16x16 32x32 48x48">
<link rel="icon" href="favicon.svg" type="image/svg+xml"><link rel="apple-touch-icon" href="apple-touch-icon.png">
<link rel="preload" href="fonts/chronium-pixel.ttf" as="font" type="font/ttf" crossorigin><link rel="stylesheet" href="report.css">{tags}</head>
<body class="report"><a class="skiplink" href="#content">Skip to content</a>{nav(current=path)}
<main id="content">{body}</main>{footer()}</body></html>"""


NAME = [(re.compile(r"\bPEMU v5’s\b"), "Chronium’s"), (re.compile(r"\bPEMU v5\b"), "Chronium"),
        (re.compile(r"\bPEMU\b"), "Chronium")]


def rename(markup):
    """Use the public name in visible prose. Tags, attributes, code and preformatted text are left alone."""
    out, skip = [], 0
    for part in re.split(r"(<[^>]+>)", markup):
        if part.startswith("<"):
            tag = re.match(r"</?(\w+)", part)
            if tag and tag[1] in ("code", "pre", "script", "style"):
                skip += -1 if part.startswith("</") else 1
            out.append(part)
        elif skip:
            out.append(part)
        else:
            for pattern, name in NAME:
                part = pattern.sub(name, part)
            out.append(part)
    return "".join(out)


def render_md(text, local_links=None):
    body = markdown.markdown(text, extensions=["tables", "fenced_code"])
    def evidence(m):
        url = html.unescape(m[1])
        if urlsplit(url).scheme or url.startswith("#"):
            return m[0]
        path, separator, fragment = url.partition("#")
        if local_links and path in local_links:
            return f'href="{html.escape(local_links[path] + separator + fragment)}"'
        rel = posixpath.normpath(posixpath.join("docs", url))
        if not (ROOT / rel.split("#")[0]).is_file():
            raise ValueError(f"Missing evidence file {rel}")
        return f'href="{REPO}/blob/{REV}/{html.escape(rel)}"'
    return rename(re.sub(r'href="([^"]+)"', evidence, body))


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
    "new-protocols": "Every firmware program with its size in instruction words.",
    "verification": "Formal proofs, random tests, outside tests and their records.",
    "info": "Pin assignments for the Tiny Tapeout tile.",
    "ethernet": "What the chip does and what the host does for 10BASE-T.",
    "fpga": "Bitstream, board loading and bench checklist.",
    "ai-usage": "How AI tools were used and what checked their work.",
}


def reference(viewer):
    cards = [(f"{name}.html", title, REFERENCE_NOTES[name]) for name, title in REFERENCE.items()]
    cards.append(("viewer.html", "Routed layout in 3D" if viewer else "Layout renders", "The routed tile, rendered from the GDS."))
    tools = [("playground/index.html", "Assembly playground", "Edit and run engine programs in the browser model."),
             ("xray-explorer/index.html", "Timing X-ray explorer", "Measured receiver response to injected glitches."),
             ("midi/index.html", "MIDI converter", "Arrange a MIDI file for the three engines.")]
    def grid(items):
        return '<div class="ref-grid">' + "".join(
            f'<article class="ref-card"><h3><a href="{url}">{html.escape(title)}</a></h3><p>{html.escape(note)}</p>'
            f'<a class="go" href="{url}">Open</a></article>' for url, title, note in items) + '</div>'
    return ('<header class="extra-title"><p class="label">Reference</p><h1>Manuals, records and tools</h1>'
            '<p>Each page opens with a short summary; the full manual is on GitHub.</p></header>'
            '<section class="chapter" id="design-documents"><p class="label">Documents</p><h2>Design documents</h2><div class="body">' + grid(cards) + '</div></section>'
            '<section class="chapter" id="hardware-and-area"><p class="label">Hardware</p><h2>Hardware and area</h2><div class="body">'
            + render_md(sections_of_writeup()["Hardware and area"].replace("<!-- area -->", "AREA-MARK")).replace("<p>AREA-MARK</p>", area(viewer))
            + '</div></section>'
            '<section class="chapter" id="browser-tools"><p class="label">Tools</p><h2>Browser tools</h2><div class="body">' + grid(tools) + '</div></section>')


def sections_of_writeup():
    parts = re.split(r"^## (.+)$", (DOCS / "writeup.md").read_text(), flags=re.M)
    return dict(zip(parts[1::2], parts[2::2]))


def redirect(title, url):
    # Preserve incoming section links when the destination is a complete manual.
    script = "" if "#" in url else f'<script>location.replace({json.dumps(url)}+location.hash)</script>'
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{title}</title>{script}'
            f'<meta name="viewport" content="width=device-width, initial-scale=1"><link rel="stylesheet" href="report.css">'
            f'<meta http-equiv="refresh" content="0;url={url}"></head><body>{nav()}<a href="{url}">{title}</a></body></html>')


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
    still = "media/render/pemu-v5-layout-top-2400.jpg"
    if (directory / "gds_render.png").is_file():
        still = "gds_render.png"
        shutil.copyfile(directory / still, out / still)
    body = ('<header class="extra-title"><h1>Routed layout</h1></header><p>'
            '<a href="tinytapeout.gds">GDS</a> · <a href="tinytapeout.oas">OASIS</a></p>'
            '<iframe id="layout-frame" title="Tiny Tapeout 3D layout viewer" style="width:100%;height:72vh;border:0" allowfullscreen></iframe>'
            '<script>document.getElementById("layout-frame").src="https://gds-viewer.tinytapeout.com/?pdk=ihp-sg13cmos5l&model="+'
            'encodeURIComponent(new URL("tinytapeout.oas",location.href).href);</script>'
            f'<noscript><style>#layout-frame{{display:none}}</style><a href="{still}"><img width="100%" src="{still}" alt="Top view of the routed layout"></a></noscript>')
    (out / "viewer.html").write_text(page("Chronium layout", body, "viewer.html"))
    return True


def publish_tools(out):
    for tool in TOOLS:
        dest = out / tool
        shutil.copytree(DOCS / tool, dest, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("*.py", "__pycache__", "check*.js", "template.html"))
        path = dest / "index.html"
        text = path.read_text()
        if tool == "playground":
            # The playground's web-embeddable template contains its own header.
            fallback = ('<noscript><style>.examples,.intro,.bench,.tour{display:none!important}</style>'
                        '<h2>Recorded UART transmission</h2><p>Two bytes sent with the same UART program.</p>'
                        '<a href="../figures/uart-comparison.svg">' + uart_figure() + '</a>'
                        '<p><a href="../media/clips/playground-uart.mp4">Watch the assembly editor run</a></p></noscript>')
            text = text.replace('<aside class="tour"', fallback + '<aside class="tour"', 1)
        elif tool == "xray-explorer":
            fallback = ('<noscript><style>.controls,.stats,.maps,.legend,#statusline{display:none!important}</style>'
                        '<figure><a href="../figures/xray-self-uart_rx.png"><img style="width:100%" src="../figures/xray-self-uart_rx.png" alt="Measured response of the modelled UART receiver to injected glitches"></a>'
                        '<figcaption>Recorded receiver map · <a href="../extras.html#timing-instruments">Watch the measurement</a></figcaption></figure></noscript>')
            text = text.replace('<div class="controls">', fallback + '<div class="controls">', 1)
        text = re.sub(r'<nav aria-label="Site">.*?</nav>|<header id="site-nav">\s*</header>', "", text, count=1, flags=re.S)
        text = re.sub(r"<footer>.*?</footer>", "", text, count=1, flags=re.S)
        text = re.sub(r'<link[^>]+href="https://fonts\.(?:googleapis|gstatic)\.com[^>]*>\s*', "", text)
        text = text.replace("</head>", '<link rel="stylesheet" href="../report.css"></head>', 1)
        text = text.replace("<body>", "<body>" + nav("../", f"{tool}/index.html"), 1)
        path.write_text(text.replace("</body>", footer("../") + "</body>", 1))


def main(output, viewer_dir=None):
    out = Path(output)
    if out.exists():
        shutil.rmtree(out)  # The output directory is the complete Pages artifact.
    out.mkdir(parents=True)
    viewer = layout(out, Path(viewer_dir) if viewer_dir else None)
    if not viewer:
        (out / "viewer.html").write_text(redirect("Layout renders", "extras.html#layout-renders"))
    assets = ["figures/v5-area.svg", "figures/v5-area.json", "figures/measure_v5_area.py",
              "figures/v5-block-diagram.svg", "figures/xray-self-uart_rx.png",
              "media/clips/playground-uart.mp4", "media/print/lab-checklist.pdf", *EXTRA_ASSETS]
    for asset in assets:
        (out / asset).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(DOCS / asset, out / asset)
    for name in ["report.js", "report.css", "extras.css", "xray-poster.jpg", "maple-frame.json", "og.jpg", "favicon.svg",
                 "favicon.ico", "favicon-32.png", "apple-touch-icon.png", "fonts/chronium-pixel.ttf",
                 "brand/lockup.png", "brand/tile-64.png", "brand/favicon-16.png"]:
        (out / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(HERE / name, out / name)
    for name in ["media/video/synthwave.mp4", "media/video/synthwave-poster.png"]:
        (out / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(DOCS / name, out / name)
    (out / "figures/uart-comparison.svg").write_text(uart_figure())
    (out / "figures/maple-checksum.svg").write_text(maple_figure())
    publish_tools(out)
    body = front(render_md)
    scripts = ["playground/pemu.js", "playground/data.js", "playground/play.js", "report.js"]
    (out / "index.html").write_text(page("Chronium: a protocol chip with calculable pin timing", body, "index.html", scripts))
    judges = report(DOCS / "judges.md", {}, local_links={
        "writeup.md": "index.html", "new-protocols.md": "new-protocols.html",
        "extras.md": "extras.html", "playground/index.html": "playground/index.html",
    })
    (out / "judges.html").write_text(page("For judges · Chronium", judges, "judges.html",
        description="A ten-minute tour of the timing guarantee, the UART playground and the protocol tests."))
    (out / "listen.html").write_text(page("Hear Chronium play", report(DOCS / "listen.md", {}),
        "listen.html", description="Hear Smooth Grooves and follow the ten simulated output pins in the piano roll."))
    (out / "extras.html").write_text(page("Extras · Chronium", extras(render_md, viewer), "extras.html",
        ["midi/band-smooth-grooves.js", "midi/band-viz.js", "midi/midi2pemu.js", "midi/songs.js",
         "midi/viz.js", "report.js"],
        "Explore Chronium’s music, signal recognition, test instruments and routed layout.", styles=["extras.css"]))
    (out / "reference.html").write_text(page("Chronium reference", reference(viewer), "reference.html"))
    aliases = {"band": ("The band", "extras.html#the-band"), "instruments": ("Timing instruments", "extras.html#timing-instruments")}
    for name, (title, url) in aliases.items():
        (out / f"{name}.html").write_text(redirect(title, url))
    for name, body in manuals(render_md).items():
        body = body.replace('<article class="manual"', f'<article class="manual" data-full-manual="{REPO}/blob/{REV}/docs/{name}.md"')
        (out / f"{name}.html").write_text(page(REFERENCE[name] + " · Chronium", body, f"{name}.html", ["report.js"], REFERENCE[name] + " for Chronium."))
    (out / ".nojekyll").touch()
    print(f"Built {out} (3D layout {'included' if viewer else 'unavailable'})")


if __name__ == "__main__":
    if sys.argv[1:] == ["--update-summary"]:
        for document in (ROOT / "README.md", DOCS / "writeup.md"):
            document.write_text(sync_summary(document.read_text()))
    else:
        main(*sys.argv[1:3])
