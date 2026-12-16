"""Art page: vaporwave renders of the chip, for fun. Off the main path (footer link and one line on the Tour), no top-nav item,
and it makes no claims about the chip.

Images are in docs/media/art/, each as a 1600 px and an 800 px WebP (every render is 16:9; the flat close-ups are 3:2).
The vaporwave ones are web copies of the owner's picked Blender finals (2560x1440, rendered on the home GPU from the
layout); the originals stay out of the repo. The 'flat-' ones are KLayout renders of the GDS, coloured by cell type.
Lightbox: art.js. Styles: art.css.
"""
import html

M = "media/art/"
# (file stem, alt text, caption). The owner's favourites, VHS and CRT, lead; the wireframes go last.
HERO = ("B-vhs", "A paused VHS frame: a pink temple of white columns under a stone dolphin arch, the word CHRONIUM in pixel letters, "
        "a green-screen monitor showing square waves and chip tiles floating over a grid floor",
        "VHS. Someone taped over the documentary.")
RENDERS = [
    ("A-crt", "A curved CRT screen: the chip die floats above a neon grid floor between two columns, a striped sun setting behind it",
     "CRT. The die floats, the sun sets, the scanlines stay."),
    ("D-vhs", "A VHS frame of a 1990s desktop: green hills, a chip icon, a dialog box with a progress bar, a dolphin and the die lying on the grass",
     "VHS. A desktop from 1995, a dolphin, and the die on the lawn."),
    ("C-vhs", "A VHS frame: three neon-striped towers stand on the die, with a column and a statue beside it and a sunset behind",
     "VHS. Three towers keeping watch."),
    ("B-crt", "A CRT screen: the column temple with the CHRONIUM sign, dolphins on the arch and a monitor of square waves",
     "CRT. A temple, a dolphin, a monitor. Standard."),
    ("E-vhs", "A VHS frame: a cluster of tower blocks with lit windows on the die, palm trees and CHRONIUM in the sky",
     "VHS. Chronium, the city. Someone left the lights on."),
    ("D-crt", "A CRT screen of the 1990s desktop scene: hills, a chip icon, a dialog box, a dolphin and the die",
     "CRT. Same desktop, thicker glass."),
    ("A-vhs", "A VHS frame: the die floating between two columns over a grid floor, with PLAY and the date in the corner",
     "VHS. Same die, worse tape."),
    ("B-web", "A 16-colour dithered picture of the temple scene, open in an old image viewer window on a blue desktop",
     "Early web. Sixteen colours, best viewed at 800 × 600."),
    ("B-low", "Low-poly columns and palms in a long row toward the sunset, with CHRONIUM glowing in the middle",
     "Low poly. The temple, lights down."),
    ("A-polished", "The die floating between two columns over a neon grid at sunset, clean, with no screen effect",
     "Polished. No tape, no tube."),
    ("X-monitor", "A beige monitor on the grid floor, showing the temple scene, with a statue, a column and a dolphin beside it",
     "A monitor showing the temple, in the temple. Probably fine."),
    ("A-wire", "A neon wireframe of the floating die scene on black: columns, palms, a striped sun",
     "Wireframe. The traces have not moved in yet."),
    ("B-wire", "A neon wireframe of the column temple and its monitor on black", "Wireframe, temple."),
    ("C-wire", "A neon wireframe of the three towers on the die, on black", "Wireframe, towers."),
]
FLAT = ("flat-die", "The whole layout seen from above as a patchwork of small coloured blocks, with purple rectangles along the bottom edge",
        "The real thing, from above. Every coloured block is one cell.")
FLAT_TILES = [
    ("flat-logic", "Tall strips of olive, green, blue and pink blocks on dark blue", "Logic, close up."),
    ("flat-flops", "Long olive bars among short brown, pink and teal blocks", "The long olive bars are flip-flops."),
    ("flat-sram-edge", "Coloured blocks stopping at a dark margin around a purple block", "Where the logic stops and a memory starts."),
    ("flat-sram-in", "A fine, regular weave of teal and brown stripes", "Inside a memory. Very tidy."),
]
ASSETS = [f"{M}{stem}-{w}.webp" for stem, *_ in [HERO, *RENDERS, FLAT, *FLAT_TILES] for w in (800, 1600)]


def figure(stem, alt, cap, sizes, w, h, cls="", lazy=True):
    """One picture: the 800 px copy in the page (1600 px on wide or dense screens), linked to the 1600 px copy,
    which art.js opens in the lightbox."""
    big = f"{M}{stem}-1600.webp"
    return (f'<figure class="{cls}"><a href="{big}" data-art>'
            f'<img src="{M}{stem}-800.webp" srcset="{M}{stem}-800.webp 800w, {big} 1600w" sizes="{sizes}" width="{w}" height="{h}" '
            f'alt="{html.escape(alt, quote=True)}"' + (' loading="lazy"' if lazy else '') + ' decoding="async"></a>'
            f'<figcaption>{cap}</figcaption></figure>')


def art_page():
    wide = "(max-width: 1100px) 100vw, 1040px"
    half = "(max-width: 700px) 100vw, 520px"
    grid = "".join(figure(s, a, c, half, 1600, 900) for s, a, c in RENDERS)
    tiles = "".join(figure(s, a, c, "(max-width: 700px) 50vw, 300px", 1500, 1000) for s, a, c in FLAT_TILES)
    return ('<div class="art">'
            '<header class="art-head"><h1 class="pix">Chip art</h1>'
            '<p class="lead">Chronium has not been fabricated. So we built it a city instead.</p>'
            '<p class="art-sub">No numbers on this page. Just a chip on holiday in 1986.</p></header>'
            + figure(*HERO, wide, 1600, 900, cls="art-hero", lazy=False)
            + f'<div class="art-grid">{grid}</div>'
            '<p class="art-note">Rendered in Blender on a home GPU from the real die layout.</p>'
            '<section class="art-flat"><h2 class="pix">The flat version</h2>'
            '<p class="art-sub">The same layout without the holiday: KLayout, colours picked by hand.</p>'
            + figure(*FLAT, "(max-width: 1100px) 100vw, 1040px", 1600, 659, cls="art-hero")
            + f'<div class="art-grid art-tiles">{tiles}</div></section>'
            '<div class="lb" id="lb" role="dialog" aria-modal="true" aria-label="Picture viewer" hidden>'
            '<figure><img alt=""><figcaption></figcaption></figure>'
            '<button type="button" class="lb-btn lb-x pix" aria-label="Close">Close</button>'
            '<button type="button" class="lb-btn lb-prev pix" aria-label="Previous picture">&lt;</button>'
            '<button type="button" class="lb-btn lb-next pix" aria-label="Next picture">&gt;</button>'
            '<span class="lb-n pix" aria-live="polite"></span></div>'
            '</div>')
