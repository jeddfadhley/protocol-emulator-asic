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
from components import (DOCS, REPO, REV, ROOT, area, draw_results,
                        maple, maple_figure, playground, source, sync_summary, uart_figure)

HERE = DOCS / "site"
SITE = "https://jeddfadhley.github.io/protocol-emulator-asic/"
DESC = ("Pin timing on PEMU v5 under matched program, host accesses and control decisions. "
        "Ten drawn transmitters decoded on the model and nine through SPI in full-chip simulation.")
TOOLS = ["playground", "xray-explorer", "midi"]
REFERENCE = {
    "isa": "Instruction set and registers", "programming": "Assembly programming",
    "new-protocols": "Firmware protocol catalogue", "verification": "Verification records",
    "info": "Datasheet and pinout", "ethernet": "Ethernet firmware", "fpga": "FPGA setup",
    "ai-usage": "AI-assisted development and review",
}


def nav(up="", current=""):
    links = [("index.html#serial-playground", "Playground"), ("index.html#protocol-draw-results", "Results"),
             ("reference.html", "Reference")]
    items = "".join(f'<a href="{up}{url}"' + (' aria-current="page"' if url == current else '') + f'>{label}</a>'
                    for url, label in links)
    return (f'<nav class="mast" aria-label="Site"><div class="inner"><a class="wordmark" href="{up}index.html">'
            f'{(HERE / "favicon.svg").read_text()}PEMU <span>v5</span></a>{items}</div></nav>')


def footer(up=""):
    return (f'<footer class="foot"><div class="inner"><b>PEMU v5</b>'
            f'<a href="{up}extras.html">Extras</a><a href="{up}reference.html">Reference</a>'
            f'<a href="{REPO}">GitHub</a></div></footer>')


def page(title, body, path, scripts=(), description=DESC):
    tags = "".join(f'<script defer src="{s}"></script>' for s in scripts)
    title = html.escape(title)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title><meta name="description" content="{description}">
<meta property="og:type" content="website"><meta property="og:title" content="{title}">
<meta property="og:description" content="{description}"><meta property="og:url" content="{SITE}{path}">
<meta property="og:image" content="{SITE}og.jpg"><meta name="twitter:card" content="summary_large_image">
<meta name="twitter:description" content="{description}"><link rel="icon" href="favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="apple-touch-icon.png"><link rel="stylesheet" href="report.css">{tags}</head>
<body class="report"><a class="skiplink" href="#content">Skip to content</a>{nav(current=path)}
<main id="content">{body}</main>{footer()}</body></html>"""


def render_md(text):
    body = markdown.markdown(text, extensions=["tables", "fenced_code"])
    def evidence(m):
        url = html.unescape(m[1])
        if urlsplit(url).scheme or url.startswith("#"):
            return m[0]
        rel = posixpath.normpath(posixpath.join("docs", url))
        if not (ROOT / rel.split("#")[0]).is_file():
            raise ValueError(f"Missing evidence file {rel}")
        return f'href="{REPO}/blob/{REV}/{html.escape(rel)}"'
    return re.sub(r'href="([^"]+)"', evidence, body)


def report(src, components, front=False):
    text = src.read_text()
    sections = re.split(r"^## (.+)$", sync_summary(text) if front else text, flags=re.M)
    first = render_md(sections[0])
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
                 f'<div class="body">{render_md(contents)}</div></section>')
    for name, markup in components.items():
        marker = f"<!-- {name} -->"
        if body.count(marker) != 1:
            raise ValueError(f"Expected one {marker} in {src.name}")
        body = body.replace(marker, markup)
    return body


def reference(viewer):
    entries = [f'<li><a href="{name}.html">{title}</a></li>' for name, title in REFERENCE.items()]
    if viewer:
        entries.append('<li><a href="viewer.html">Routed layout in 3D</a></li>')
    return ('<header class="extra-title"><h1>Reference</h1></header><section class="chapter"><h2>Design documents</h2>'
            '<div><ul class="reference-list">' + "".join(entries) + '</ul></div></section>'
            '<section class="chapter"><h2>Browser tools</h2><ul class="reference-list">'
            '<li><a href="playground/index.html">Assembly playground</a></li>'
            '<li><a href="xray-explorer/index.html">Timing X-ray explorer</a></li>'
            '<li><a href="midi/index.html">MIDI converter</a></li></ul></section>')


def redirect(title, url):
    # Preserve incoming section links when the destination is a complete manual.
    script = "" if "#" in url else f'<script>location.replace({json.dumps(url)}+location.hash)</script>'
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{title}</title>{script}'
            f'<meta http-equiv="refresh" content="0;url={url}"></head><body><a href="{url}">{title}</a></body></html>')


def layout(out, directory):
    if not directory or not all((directory / name).is_file() for name in ("tinytapeout.gds", "tinytapeout.oas", "gds_render.png")):
        return False
    for name in ("tinytapeout.gds", "tinytapeout.oas", "gds_render.png"):
        shutil.copyfile(directory / name, out / name)
    body = ('<header class="extra-title"><h1>Routed layout</h1></header><p>'
            '<a href="tinytapeout.gds">GDS</a> · <a href="tinytapeout.oas">OASIS</a></p>'
            '<iframe id="layout-frame" title="Tiny Tapeout 3D layout viewer" style="width:100%;height:72vh;border:0" allowfullscreen></iframe>'
            '<script>document.getElementById("layout-frame").src="https://gds-viewer.tinytapeout.com/?pdk=ihp-sg13cmos5l&model="+'
            'encodeURIComponent(new URL("tinytapeout.oas",location.href).href);</script>'
            '<noscript><style>#layout-frame{display:none}</style><a href="gds_render.png"><img width="100%" src="gds_render.png" alt="Routed layout"></a></noscript>')
    (out / "viewer.html").write_text(page("PEMU v5 layout", body, "viewer.html"))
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
        text = text.replace("<body>", "<body>" + nav("../"), 1)
        path.write_text(text.replace("</body>", footer("../") + "</body>", 1))


def main(output, viewer_dir=None):
    out = Path(output)
    if out.exists():
        shutil.rmtree(out)  # The output directory is the complete Pages artifact.
    out.mkdir(parents=True)
    viewer = layout(out, Path(viewer_dir) if viewer_dir else None)
    if not viewer:
        (out / "viewer.html").write_text(redirect("Layout records", f"{REPO}/blob/{REV}/docs/v5-layout-notes.md"))
    assets = ["figures/v5-area.svg", "figures/v5-block-diagram.svg", "figures/v5-band.svg",
              "figures/xray-self-uart_rx.png", "media/audio/smooth-grooves-band.mp3",
              "media/clips/playground-uart.mp4", "media/clips/xray-paint-live.mp4"]
    for asset in assets:
        (out / asset).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(DOCS / asset, out / asset)
    for name in ["report.js", "report.css", "xray-poster.jpg", "maple-frame.json", "og.jpg", "favicon.svg", "favicon-32.png", "apple-touch-icon.png"]:
        shutil.copyfile(HERE / name, out / name)
    (out / "figures/uart-comparison.svg").write_text(uart_figure())
    (out / "figures/maple-checksum.svg").write_text(maple_figure())
    publish_tools(out)
    hero_actions = ('<p class="hero-actions"><a class="btn" href="#serial-playground">Try the emulator →</a>'
                    '<a class="secondary" href="#protocol-draw-results">See the ten results ↓</a></p>'
                    '<p class="replay"><a href="#limits-and-reproduction">python3 test/stranger_rtl.py test2</a> · tested at 9710d38</p>')
    body = report(DOCS / "writeup.md", {"hero-actions": hero_actions, "playground": playground(), "maple": maple(),
                  "draws": draw_results(), "area": area()}, front=True)
    if viewer:
        body = body.replace("Hardware block diagram</a>", 'Hardware block diagram</a> · <a href="viewer.html">3D layout</a>')
    scripts = ["playground/pemu.js", "playground/data.js", "playground/play.js", "report.js"]
    (out / "index.html").write_text(page("Pin timing on PEMU v5", body, "index.html", scripts))
    band = ('<div class="media"><audio controls preload="metadata" aria-label="Smooth Grooves" id="band-audio" src="media/audio/smooth-grooves-band.mp3"></audio>'
            '<div data-band="smooth-grooves" data-audio="band-audio"></div><noscript><a href="figures/v5-band.svg">'
            '' + (DOCS / "figures/v5-band.svg").read_text() + '</a></noscript></div>'
            '<p><a href="media/audio/smooth-grooves-band.mp3">Open the recording</a> · <a href="midi/index.html">MIDI converter</a></p>')
    instrument = ('<figure class="media"><video controls playsinline preload="metadata" poster="xray-poster.jpg" '
                  'aria-label="Timing X-ray measurement" src="media/clips/xray-paint-live.mp4"></video>'
                  '<figcaption>UART receiver model during a glitch sweep. <a href="figures/xray-self-uart_rx.png">Full-size map</a></figcaption></figure>'
                  '<p><a href="xray-explorer/index.html">Run the timing X-ray</a> · <a href="media/clips/xray-paint-live.mp4">Open the recording</a></p>')
    body = report(DOCS / "extras.md", {"band": band, "instrument": instrument})
    (out / "extras.html").write_text(page("Firmware experiments · PEMU v5", body, "extras.html",
        ["midi/band-smooth-grooves.js", "midi/band-viz.js", "report.js"],
        "PEMU v5 signal recognition, simulated band recording and timing instruments."))
    (out / "reference.html").write_text(page("PEMU v5 reference", reference(viewer), "reference.html"))
    aliases = {"judges": ("Pin timing on PEMU v5", "index.html"), "band": ("The band", "extras.html#the-band"),
               "listen": ("Band recording", "extras.html#the-band"), "instruments": ("Timing instruments", "extras.html#timing-instruments")}
    for name, (title, url) in aliases.items():
        (out / f"{name}.html").write_text(redirect(title, url))
    for name, body in manuals(render_md).items():
        body = body.replace('<article class="manual"', f'<article class="manual" data-full-manual="{REPO}/blob/{REV}/docs/{name}.md"')
        (out / f"{name}.html").write_text(page(REFERENCE[name] + " · PEMU v5", body, f"{name}.html", ["report.js"], REFERENCE[name] + " for PEMU v5."))
    (out / ".nojekyll").touch()
    print(f"Built {out} (3D layout {'included' if viewer else 'unavailable'})")


if __name__ == "__main__":
    if sys.argv[1:] == ["--update-summary"]:
        for document in (ROOT / "README.md", DOCS / "writeup.md"):
            document.write_text(sync_summary(document.read_text()))
    else:
        main(*sys.argv[1:3])
