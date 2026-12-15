"""Reference entries for firmware outside the front-page demos, from extras.md. The layout renders moved to tour.html."""
import re
from html import escape

from components import DOCS

ASSETS = [
    "figures/vga-synthwave.png",
    "media/audio/smooth-grooves-band.mp3",
]


def anchor(label):
    return re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")


def firmware_entries(render):
    """(anchor, title, description html, sources html) for each '## ' entry of extras.md."""
    _, *parts = re.split(r"^## (.+)$", (DOCS / "extras.md").read_text(), flags=re.M)
    entries = []
    for title, body in zip(parts[::2], parts[1::2]):
        description, evidence = body.strip().rsplit("\n\n", 1)
        entries.append((anchor(title), title, render(description), render(evidence)))
    return entries


def more_firmware(render):
    cards = []
    for key, title, description, sources in firmware_entries(render):
        image = ('<a href="figures/vga-synthwave.png"><img class="pixel" src="figures/vga-synthwave.png" width="640" height="480" '
                 'alt="A frame of the VGA scene: a car on a road toward a striped sun"></a>') if key == "vga-video" else ""
        cards.append(f'<article class="ref-card" id="{key}"><h3>{escape(title)}</h3>{image}{description}{sources}</article>')
    firmware = ('<section class="chapter" id="more-firmware"><p class="label">Firmware</p><h2>More firmware</h2>'
                '<div class="body"><div class="ref-grid">' + "".join(cards) + '</div></div></section>')
    return firmware
