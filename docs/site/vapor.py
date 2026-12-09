"""Vaporwave decoration for the plainer pages (Reference, Verification, Results, manuals, Power).

One pixel scene per page in existing whitespace (beside the page title, or in the right margin on wide
screens), and Win95-style window chrome on code listings and the Results panels. Nothing goes behind
text, nothing changes page height. The write-up, the landing page and the tour are never decorated.
Art: docs/site/vapor/*, drawn by make_vapor_art.py. Styles: vapor.css. Close-button easter egg: vapor.js.
"""
import re

SCALE = 3  # whole-pixel scale for the scenes
SIZES = {"temple": (84, 40), "bust-wide": (84, 40), "bust-tall": (56, 76), "column-tall": (56, 76)}
MANUALS = ("isa", "programming", "new-protocols", "info", "ai-usage")
# page -> (scene, where): "head" sits beside the title; "margin" sits in the right page margin.
SCENES = {"reference.html": ("temple", "head"), "power.html": ("temple", "head"),
          "verification.html": ("bust-tall", "margin"), "results.html": ("column-tall", "margin"),
          **{f"{m}.html": ("bust-wide", "head") for m in MANUALS}}
ASSETS = [f"vapor/{name}.png" for name in SIZES] + ["vapor/buttons.svg"]


def decorate(body, path):
    """Return (body, decorated?) with the page's scene and window chrome added."""
    if path not in SCENES:
        return body, False
    name, where = SCENES[path]
    w, h = SIZES[name]
    img = (f'<img class="vp-scene vp-{where}" src="vapor/{name}.png" width="{w * SCALE}" height="{h * SCALE}" '
           'alt="" aria-hidden="true" decoding="async">')
    body = re.sub(r'(<header class="(?:doc-head|extra-title)">)', lambda m: m.group(1) + img, body, count=1)
    # Code listings become small windows; the title is the page's name as an 8.3 file name.
    title = path.removesuffix(".html").replace("-", "")[:8].upper() + ".TXT"
    body = re.sub(r"<pre>(.*?)</pre>", lambda m: f'<div class="w95" data-title="{title}"><pre>{m.group(1)}</pre></div>',
                  body, flags=re.S)
    body = body.replace('<div class="scope">', '<div class="scope w95">')
    return body, True
