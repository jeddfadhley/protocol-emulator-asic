"""Build the GitHub Pages site: the write-up and docs as web pages.

    python3 docs/site/build_site.py <out_dir> [<viewer_dir>]

- docs/writeup.md becomes index.html; the other docs become <name>.html.
- Links between docs point at the .html pages; links to code (../sw/...)
  point at the file on GitHub, so every link works on the site.
- docs/figures and the browser playground (docs/playground) are copied.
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
BLOB = REPO + "/blob/main/docs/"
PDK = "ihp-sg13cmos5l"

# (file, page, menu label); the order is the menu order
PAGES = [
    ("writeup.md", "index.html", "Write-up"),
    ("isa.md", "isa.html", "Instruction set"),
    ("programming.md", "programming.html", "Programming"),
    ("new-protocols.md", "new-protocols.html", "Protocols"),
    ("ethernet.md", "ethernet.html", "Ethernet"),
    ("verification.md", "verification.html", "Verification"),
    ("fpga.md", "fpga.html", "FPGA"),
    ("info.md", "info.html", "Datasheet"),
    ("ai-usage.md", "ai-usage.html", "AI usage"),
]
PAGE_OF = {src: page for src, page, _ in PAGES}

CSS = """
:root { --fg:#1d232b; --muted:#5b6673; --bg:#fcfcfa; --line:#dfe2e6;
        --code:#f1f3f5; --link:#0b63c5; --accent:#2f7f7a; }
@media (prefers-color-scheme: dark) {
  :root { --fg:#e3e6ea; --muted:#9aa4b0; --bg:#15181c; --line:#2c3238;
          --code:#1f242a; --link:#6cb0ff; --accent:#5fbcb5; } }
* { box-sizing: border-box; }
body { margin:0; background:var(--bg); color:var(--fg);
       font:17px/1.6 -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; }
nav { position:sticky; top:0; z-index:1; background:var(--bg);
      border-bottom:1px solid var(--line); }
nav div { max-width:52rem; margin:0 auto; padding:.6rem 1.25rem;
          display:flex; flex-wrap:wrap; gap:.2rem 1rem; font-size:.92rem; }
nav a { color:var(--muted); text-decoration:none; white-space:nowrap; }
nav a:hover, nav a.here { color:var(--fg); }
nav a.here { font-weight:600; }
nav .brand { color:var(--accent); font-weight:700; margin-right:.4rem; }
main { max-width:52rem; margin:0 auto; padding:1.5rem 1.25rem 4rem; }
h1 { font-size:2rem; line-height:1.2; margin:1rem 0 1rem; }
h2 { font-size:1.45rem; margin:2.4rem 0 .8rem; padding-top:.4rem;
     border-top:1px solid var(--line); }
h3 { font-size:1.15rem; margin:1.8rem 0 .6rem; }
a { color:var(--link); }
code { font:.88em/1.4 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
       background:var(--code); padding:.1em .3em; border-radius:4px; }
pre { background:var(--code); padding:.9rem 1rem; border-radius:8px;
      overflow-x:auto; line-height:1.45; }
pre code { background:none; padding:0; font-size:.85em; }
table { border-collapse:collapse; margin:1rem 0; display:block; overflow-x:auto;
        font-size:.92rem; }
th, td { border:1px solid var(--line); padding:.35rem .65rem; text-align:left;
         vertical-align:top; }
th { background:var(--code); }
img { max-width:100%; height:auto; display:block; margin:1rem auto .4rem;
      background:#fff; border-radius:6px; }
img + em, p > em:only-child { color:var(--muted); font-size:.92rem; }
blockquote { margin:1rem 0; padding:.1rem 1rem; border-left:3px solid var(--accent);
             color:var(--muted); }
footer { max-width:52rem; margin:0 auto; padding:1rem 1.25rem 3rem;
         color:var(--muted); font-size:.85rem; border-top:1px solid var(--line); }
"""


def fix_links(text, src):
    """Point each relative link at the right place on the site or GitHub."""
    def repl(m):
        bang, label, target = m.group(1), m.group(2), m.group(3)
        if re.match(r"[a-z]+:|#|/", target):
            return m.group(0)
        path, _, frag = target.partition("#")
        frag = "#" + frag if frag else ""
        if path in PAGE_OF:
            new = PAGE_OF[path] + frag
        elif path.startswith("playground/"):
            new = target
        elif path.startswith("figures/") and not path.endswith(".py"):
            new = target
        elif path == "../README.md":
            new = REPO + frag
        else:
            new = BLOB + path + frag   # code: show it on GitHub
        return f"{bang}[{label}]({new})"
    return re.sub(r"(!?)\[([^\]]*)\]\(([^)\s]+)\)", repl, text)


def nav(here, viewer):
    links = [f'<a class="brand" href="index.html">PEMU</a>']
    for _, page, label in PAGES:
        cls = ' class="here"' if page == here else ""
        links.append(f'<a{cls} href="{page}">{label}</a>')
    links.append('<a href="playground/index.html">Playground</a>')
    if viewer:
        links.append('<a href="viewer.html">3D chip viewer</a>')
    links.append(f'<a href="{REPO}">GitHub</a>')
    return "<nav><div>" + "".join(links) + "</div></nav>"


def page(title, body, here, viewer):
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<style>{CSS}</style></head>
<body>{nav(here, viewer)}<main>{body}</main>
<footer>PEMU, a programmable protocol emulator chip for Tiny Tapeout (IHP 130 nm).
Source, tests and layout: <a href="{REPO}">{REPO.removeprefix("https://")}</a>.
This site is built from the Markdown in <code>docs/</code> by
<code>docs/site/build_site.py</code>.</footer></body></html>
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
        m = re.search(r"^#\s+(.+)$", text, re.M)
        title = re.sub(r"[`*]", "", m.group(1)) if m else "PEMU"
        (out / dst).write_text(page(title, body, dst, viewer))

    shutil.copytree(DOCS / "figures", out / "figures",
                    ignore=shutil.ignore_patterns("*.py", "__pycache__"))
    shutil.copytree(DOCS / "playground", out / "playground",
                    ignore=shutil.ignore_patterns("*.py", "__pycache__", "check*.js",
                                                  "template.html"))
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
