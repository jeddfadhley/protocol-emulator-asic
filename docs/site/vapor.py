"""Vaporwave decoration for the plainer pages (Reference, Results, manuals).

One pixel scene beside the Reference title, in existing whitespace, and Win95-style window chrome on code
listings and the Results panels. Nothing goes behind text, nothing changes page height. The write-up, the landing page and the tour are never decorated.
Art: docs/site/vapor/*, drawn by make_vapor_art.py. Styles: vapor.css. Close-button easter egg: vapor.js.
"""
import re

SCALE = 3  # whole-pixel scale for the scenes
SIZES = {"temple": (84, 36)}
MANUALS = ("isa", "programming", "new-protocols", "info", "ai-usage")
# page -> (scene, where): "head" sits beside the title.
SCENES = {"reference.html": ("temple", "head")}
# Pages whose code listings and panels get the window chrome (no scene on the manuals).
CHROME = {"results.html", *(f"{m}.html" for m in MANUALS)}
# frame-*.svg: the pillars and sun, once around the write-up's layer render, now around the front page video; frame-vine.svg climbs the pillars (owner, 21 Dec).
ASSETS = ([f"vapor/{name}.png" for name in SIZES] + ["vapor/buttons.svg"]
          + [f"vapor/frame-{part}.svg" for part in ("sun", "capital", "shaft", "base", "vine")])


def decorate(body, path):
    """Return (body, decorated?) with the page's scene and window chrome added."""
    if path not in SCENES and path not in CHROME:
        return body, False
    if path in SCENES:
        name, where = SCENES[path]
        w, h = SIZES[name]
        img = (f'<img class="vp-scene vp-{where}" src="vapor/{name}.png" width="{w * SCALE}" height="{h * SCALE}" '
               'alt="" aria-hidden="true" decoding="async">')
        body = re.sub(r'(<header class="(?:doc-head|extra-title)">)', lambda m: m.group(1) + img, body, count=1)
        if path not in CHROME:
            return body, True
    # Code listings become small windows; the title is the page's name as an 8.3 file name.
    title = path.removesuffix(".html").replace("-", "")[:8].upper() + ".TXT"
    body = re.sub(r"<pre>(.*?)</pre>", lambda m: f'<div class="w95" data-title="{title}"><pre>{m.group(1)}</pre></div>',
                  body, flags=re.S)
    body = body.replace('<div class="scope">', '<div class="scope w95">')
    return body, True
