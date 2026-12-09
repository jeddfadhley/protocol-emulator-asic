"""Reference entries for firmware outside the front-page demos, and the layout renders, from extras.md."""
import re
from html import escape

from components import DOCS

ASSETS = [
    "figures/vga-synthwave.png",
    "media/audio/smooth-grooves-band.mp3",
    "media/render/pemu-v5-hero-1200.webp", "media/render/pemu-v5-hero-2400.jpg",
    "media/render/pemu-v5-layout-top-1200.webp", "media/render/pemu-v5-layout-top-2400.jpg",
]


def renders():
    stills = []
    for name, height, label, alt in [
        ("hero", 675, "Three-quarter view", "Angled view of the gold power straps above the blue and copper signal wiring"),
        ("layout-top", 510, "Top view", "The routed tile seen from above with four rectangular SRAM macros along the bottom"),
    ]:
        prefix = f"media/render/pemu-v5-{name}"
        stills.append(f'<a href="{prefix}-2400.jpg"><figure><img loading="lazy" src="{prefix}-1200.webp" width="1200" '
                      f'height="{height}" alt="{alt}"><figcaption>{label} <span>2,400 px</span></figcaption></figure></a>')
    return '<div class="render-gallery">' + "".join(stills) + '</div>'


def anchor(label):
    return {"3D layout renders": "layout-renders"}.get(label, re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-"))


def firmware_entries(render):
    """(anchor, title, description html, sources html) for each '## ' entry of extras.md."""
    _, *parts = re.split(r"^## (.+)$", (DOCS / "extras.md").read_text(), flags=re.M)
    entries = []
    for title, body in zip(parts[::2], parts[1::2]):
        description, evidence = body.strip().rsplit("\n\n", 1)
        entries.append((anchor(title), title, render(description), render(evidence)))
    return entries


def more_firmware(render):
    cards, layout = [], ""
    for key, title, description, sources in firmware_entries(render):
        if key == "layout-renders":
            layout = (f'<section class="chapter" id="layout-renders"><p class="label">Layout</p><h2>{escape(title)}</h2>'
                      f'<div class="body">{description}{renders()}{sources}</div></section>')
            continue
        image = ('<a href="figures/vga-synthwave.png"><img class="pixel" src="figures/vga-synthwave.png" width="640" height="480" '
                 'alt="A frame of the VGA scene: a car on a road toward a striped sun"></a>') if key == "vga-video" else ""
        cards.append(f'<article class="ref-card" id="{key}"><h3>{escape(title)}</h3>{image}{description}{sources}</article>')
    firmware = ('<section class="chapter" id="more-firmware"><p class="label">Firmware</p><h2>More firmware</h2>'
                '<div class="body"><div class="ref-grid">' + "".join(cards) + '</div></div></section>')
    return firmware, layout
