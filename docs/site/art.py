"""Art page: vaporwave renders of the chip, for fun. Off the main path (footer link and one line on the Reference page),
no top-nav item, and it makes no claims about the chip.

One "art board": the hero render big in the centre of a 6-column grid, the other renders and the flat die pictures
in a ring around it, placed so that no two shots of the same scene touch. On phones: the hero, then a 2-column mosaic.

Images are in docs/media/art/, each as a 1600 px and an 800 px WebP (renders 16:9, flat close-ups 3:2, flat die 2.4:1).
The vaporwave ones are web copies of the owner's picked Blender finals (2560x1440, rendered on the home GPU from the
layout); the originals stay out of the repo. The 'flat-' ones are KLayout renders of the GDS, one colour per poly or
metal layer in the renders' palette (scratchpad gdsflat/scripts/render_vapor.py, --palette=vapor).
E-vhs is left out: it has a glow blob. Lightbox: art.js. Styles: art.css.
"""
import html

M = "media/art/"
HERO = ("B-vhs", "A paused VHS frame: a pink temple of white columns under a stone dolphin arch, the word CHRONIUM in pixel letters, "
        "a green-screen monitor showing square waves and chip tiles floating over a grid floor", "VHS", 1600, 900)
# (file stem, alt text, style tag, width, height, desktop grid-area "row / col / row-end / col-end").
# Listed in phone order (2 columns; a 2-wide desktop tile spans both phone columns). The hero sits at 2 / 2 / 6 / 6.
TILES = [
    ("A-crt", "A curved CRT screen: the chip die floats above a neon grid floor between two columns, a striped sun setting behind it",
     "CRT", 1600, 900, "1 / 2 / 2 / 3"),
    ("flat-logic", "The real layout, close up: rows of logic cells in orange, pink and cyan on deep purple", "Die", 1600, 1067, "2 / 1 / 3 / 2"),
    ("D-vhs", "A VHS frame of a 1990s desktop: green hills, a chip icon, a dialog box with a progress bar, a dolphin and the die lying on the grass",
     "VHS", 1600, 900, "1 / 5 / 2 / 6"),
    ("C-wire", "A neon wireframe of the three towers on the die, on black", "Wireframe", 1600, 900, "2 / 6 / 3 / 7"),
    ("flat-sram-in", "The real layout inside a memory block: a fine, regular weave of cyan and pink stripes", "Die", 1600, 1067, "1 / 3 / 2 / 5"),
    ("B-crt", "A CRT screen: the column temple with the CHRONIUM sign, dolphins on the arch and a monitor of square waves",
     "CRT", 1600, 900, "1 / 1 / 2 / 2"),
    ("flat-flops", "The real layout, close up: long rows of flip-flops and buffers in orange and pink, crossed by cyan power straps",
     "Die", 1600, 1067, "4 / 1 / 5 / 2"),
    ("C-vhs", "A VHS frame: three neon-striped towers stand on the die, with a column and a statue beside it and a sunset behind",
     "VHS", 1600, 900, "3 / 1 / 4 / 2"),
    ("A-wire", "A neon wireframe of the floating die scene on black: columns, palms, a striped sun", "Wireframe", 1600, 900, "4 / 6 / 5 / 7"),
    ("X-monitor", "A beige monitor on the grid floor, showing the temple scene, with a statue, a column and a dolphin beside it",
     "Monitor", 1600, 900, "6 / 4 / 7 / 5"),
    ("B-web", "A 16-colour dithered picture of the temple scene, open in an old image viewer window on a blue desktop",
     "Early web", 1600, 900, "1 / 6 / 2 / 7"),
    ("flat-die", "The whole real layout from above: a purple field of logic striped with cyan power straps, and four memory blocks along the bottom edge",
     "Die", 1600, 660, "6 / 2 / 7 / 4"),
    ("A-polished", "The die floating between two columns over a neon grid at sunset, clean, with no screen effect", "Clean", 1600, 900, "5 / 1 / 6 / 2"),
    ("D-crt", "A CRT screen of the 1990s desktop scene: hills, a chip icon, a dialog box, a dolphin and the die", "CRT", 1600, 900, "5 / 6 / 6 / 7"),
    ("B-low", "Low-poly columns and palms in a long row toward the sunset, with CHRONIUM glowing in the middle", "Low poly", 1600, 900, "6 / 1 / 7 / 2"),
    ("flat-sram-edge", "The real layout where logic cells stop at a dark margin around a memory block", "Die", 1600, 1067, "3 / 6 / 4 / 7"),
    ("A-vhs", "A VHS frame: the die floating between two columns over a grid floor, with PLAY and the date in the corner",
     "VHS", 1600, 900, "6 / 5 / 7 / 6"),
    ("B-wire", "A neon wireframe of the column temple and its monitor on black", "Wireframe", 1600, 900, "6 / 6 / 7 / 7"),
]
ASSETS = [f"{M}{t[0]}-{w}.webp" for t in [HERO, *TILES] for w in (800, 1600)]


def is_wide(area):
    """True for a tile more than one column wide on the desktop board."""
    r0, c0, r1, c1 = map(int, area.split("/"))
    return c1 - c0 > 1


def tile(stem, alt, tag, w, h, area, sizes, cls="", lazy=True):
    """One picture on the board: the 800 px copy (1600 px on big or dense screens), linked to the 1600 px copy,
    which art.js opens in the lightbox. The style tag shows on hover and in the lightbox."""
    big = f"{M}{stem}-1600.webp"
    wide = " wide" if is_wide(area) else ""
    return (f'<figure class="{cls}{wide}"' + (f' style="--a:{area}"' if area else '') + f'><a href="{big}" data-art>'
            f'<img src="{M}{stem}-800.webp" srcset="{M}{stem}-800.webp 800w, {big} 1600w" sizes="{sizes}" width="{w}" height="{h}" '
            f'alt="{html.escape(alt, quote=True)}"' + (' loading="lazy"' if lazy else '') + ' decoding="async"></a>'
            f'<figcaption class="pix">{tag}</figcaption></figure>')


def art_page():
    small = "(max-width: 899px) 50vw, 200px"
    board = (tile(*HERO, "2 / 2 / 6 / 6", "(max-width: 899px) 100vw, 780px", cls="art-hero", lazy=False)
            
             + "".join(tile(*t, "(max-width: 899px) 100vw, 400px" if is_wide(t[5]) else small) for t in TILES))
    return ('<div class="art">'
            '<header class="art-head"><h1 class="pix">Chip art</h1>'
            '<p class="lead">This page serves no other purpose than to show off some cool art.</p></header>'
            f'<div class="board-wrap"><div class="board">{board}</div></div>'
            '<p class="art-note">Rendered in Blender on a home GPU from the real die layout. The flat tiles are the layout itself.</p>'
            '<div class="lb" id="lb" role="dialog" aria-modal="true" aria-label="Picture viewer" hidden>'
            '<figure><img alt=""><figcaption class="pix"></figcaption></figure>'
            '<button type="button" class="lb-btn lb-x pix" aria-label="Close">Close</button>'
            '<button type="button" class="lb-btn lb-prev pix" aria-label="Previous picture">&lt;</button>'
            '<button type="button" class="lb-btn lb-next pix" aria-label="Next picture">&gt;</button>'
            '<span class="lb-n pix" aria-live="polite"></span></div>'
            '</div>')
