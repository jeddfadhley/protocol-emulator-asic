"""Art page: vaporwave renders of the chip, for fun. Off the main path (footer link and one line on the Reference page),
no top-nav item, and it makes no claims about the chip.

One "art board": the hero render big in the centre of a 6-column grid, the other renders and the flat die pictures
in a ring around it, placed so that no two shots of the same scene touch. On phones: the hero, then a 2-column mosaic.

Images are in docs/media/art/, each as a 2560, a 1600 and an 800 px WebP (renders 16:9, flat close-ups 3:2, flat die 2.4:1),
served by srcset; the lightbox opens the 2560 px copy. The vaporwave ones are web copies of the owner's picked Blender
finals (2560x1440, rendered on the home GPU from the layout; round 1 A- to X-, round 2 z-, one look per scene except
z-city); the originals stay out of the repo. The 'flat-' ones are KLayout renders of the GDS at 3600 px (full die 4800 px),
one colour per poly or metal layer in the renders' palette (scratchpad gdsflat/scripts/render_vapor.py, --palette=vapor,
full die --dim=0.55). Left out: E-vhs (glow blob), and A-vhs, A-polished, B-crt, D-crt (repeat looks of a scene).
Lightbox: art.js. Styles: art.css.
"""
import html

M = "media/art/"
HERO = ("B-vhs", "A paused VHS frame: a pink temple of white columns under a stone dolphin arch, the word CHRONIUM in pixel letters, "
        "a green-screen monitor showing square waves and chip tiles floating over a grid floor", "VHS", 1600, 900)
# (file stem, alt text, style tag, width, height, desktop grid-area "row / col / row-end / col-end").
# Listed in phone order (2 columns; a 2-wide desktop tile spans both phone columns). The hero sits at 3 / 2 / 7 / 6 on an 8-row board;
# no two tiles of one scene, one look (CRT, VHS, ...) or two dark shots share an edge, on desktop or phone.
TILES = [
    ("z-city-crt", "A curved CRT screen: the die as a neon city, a field of orange cell blocks beside four glowing tower blocks, mirrored in a dark floor",
     "CRT", 1600, 900, "1 / 1 / 3 / 3"),
    ("flat-flops", "The real layout, close up: long rows of flip-flops and buffers in orange and pink, crossed by cyan power straps",
     "Die", 1600, 1067, "2 / 3 / 3 / 4"),
    ("D-vhs", "A VHS frame of a 1990s desktop: green hills, a chip icon, a dialog box with a progress bar, a dolphin and the die lying on the grass",
     "VHS", 1600, 900, "1 / 6 / 2 / 7"),
    ("z-orbit", "The die at the centre of dashed neon orbits in a starfield, with three crystal planets, one inside a purple ring",
     "Clean", 1600, 900, "8 / 3 / 9 / 4"),
    ("A-crt", "A curved CRT screen: the chip die floats above a neon grid floor between two columns, a striped sun setting behind it",
     "CRT", 1600, 900, "8 / 1 / 9 / 2"),
    ("z-pool-vhs", "A VHS frame: a pool whose floor is the die layout, set in pink checkerboard tiles beside a colonnade and a stair",
     "VHS", 1600, 900, "1 / 3 / 2 / 4"),
    ("z-shrine", "A night shrine: the chip on a stone altar ringed by candles, under a pyramid of old monitors that show the layout, between two columns",
     "Clean", 1600, 900, "4 / 6 / 5 / 7"),
    ("flat-sram-edge", "The real layout where logic cells stop at a dark margin around a memory block",
     "Die", 1600, 1067, "6 / 6 / 7 / 7"),
    ("B-low", "Low-poly columns and palms in a long row toward the sunset, with CHRONIUM glowing in the middle",
     "Low poly", 1600, 900, "8 / 2 / 9 / 3"),
    ("X-monitor", "A beige monitor on the grid floor, showing the temple scene, with a statue, a column and a dolphin beside it",
     "Monitor", 1600, 900, "7 / 1 / 8 / 2"),
    ("z-bubble-crt", "A curved CRT screen: the chip inside a glass bubble ring over a bright blue sea, with low-poly palm islands and clouds",
     "CRT", 1600, 900, "5 / 6 / 6 / 7"),
    ("flat-sram-in", "The real layout inside a memory block: a fine, regular weave of cyan and pink stripes",
     "Die", 1600, 1067, "1 / 4 / 2 / 6"),
    ("z-city", "The die as a neon city, clean: a field of orange cell blocks beside four glowing tower blocks, mirrored in a dark floor",
     "Clean", 1600, 900, "7 / 2 / 8 / 3"),
    ("C-wire", "A neon wireframe of the three towers on the die, on black",
     "Wireframe", 1600, 900, "6 / 1 / 7 / 2"),
    ("C-vhs", "A VHS frame: three neon-striped towers stand on the die, with a column and a statue beside it and a sunset behind",
     "VHS", 1600, 900, "4 / 1 / 5 / 2"),
    ("z-monolith-crt", "A curved CRT screen: the chip stands on end like a monolith in a pink desert at sunset, its die glowing in a cyan frame",
     "CRT", 1600, 900, "5 / 1 / 6 / 2"),
    ("B-web", "A 16-colour dithered picture of the temple scene, open in an old image viewer window on a blue desktop",
     "Early web", 1600, 900, "8 / 4 / 9 / 5"),
    ("z-exploded", "An exploded view of the chip in space: the package, the die and each metal layer lifted apart in glowing cyan and pink sheets",
     "Clean", 1600, 900, "2 / 4 / 3 / 5"),
    ("flat-die", "The whole real layout from above: a purple field of logic striped with cyan power straps, and four memory blocks along the bottom edge",
     "Die", 1600, 659, "7 / 3 / 8 / 5"),
    ("A-wire", "A neon wireframe of the floating die scene on black: columns, palms, a striped sun",
     "Wireframe", 1600, 900, "3 / 1 / 4 / 2"),
    ("z-ocean-vhs", "A VHS frame in pastel pink and lilac: the chip floats over a glassy sea between two rows of white columns, a white sun behind it",
     "VHS", 1600, 900, "2 / 5 / 3 / 6"),
    ("z-ziggurat", "The chip as a stepped ziggurat of pins and glowing lights on a cyan grid, palms on both sides and a light beam rising into a sunset",
     "Clean", 1600, 900, "7 / 5 / 9 / 7"),
    ("flat-logic", "The real layout, close up: rows of logic cells in orange, pink and cyan on deep purple",
     "Die", 1600, 1067, "3 / 6 / 4 / 7"),
    ("B-wire", "A neon wireframe of the column temple and its monitor on black",
     "Wireframe", 1600, 900, "2 / 6 / 3 / 7"),
]
ASSETS = [f"{M}{t[0]}-{w}.webp" for t in [HERO, *TILES] for w in (800, 1600, 2560)]


def is_wide(area):
    """True for a tile more than one column wide on the desktop board."""
    r0, c0, r1, c1 = map(int, area.split("/"))
    return c1 - c0 > 1


def tile(stem, alt, tag, w, h, area, sizes, cls="", lazy=True):
    """One picture on the board: the 800 px copy (1600 or 2560 px on big or dense screens), linked to the 2560 px copy,
    which art.js opens in the lightbox. The style tag shows on hover and in the lightbox."""
    big = f"{M}{stem}-2560.webp"
    wide = " wide" if is_wide(area) else ""
    return (f'<figure class="{cls}{wide}"' + (f' style="--a:{area}"' if area else '') + f'><a href="{big}" data-art>'
            f'<img src="{M}{stem}-800.webp" srcset="{M}{stem}-800.webp 800w, {M}{stem}-1600.webp 1600w, {big} 2560w" sizes="{sizes}" width="{w}" height="{h}" '
            f'alt="{html.escape(alt, quote=True)}"' + (' loading="lazy"' if lazy else '') + ' decoding="async"></a>'
            f'<figcaption class="pix">{tag}</figcaption></figure>')


def art_page():
    small = "(max-width: 899px) 50vw, 200px"
    board = (tile(*HERO, "3 / 2 / 7 / 6", "(max-width: 899px) 100vw, 780px", cls="art-hero", lazy=False)
             + "".join(tile(*t, "(max-width: 899px) 100vw, 400px" if is_wide(t[5]) else small) for t in TILES))
    return ('<div class="art">'
            '<header class="art-head"><h1 class="pix">Chip renders</h1>'
            '<p class="lead">This page serves no other purpose than to show off some cool renders.</p></header>'
            f'<div class="board-wrap"><div class="board">{board}</div></div>'
            '<div class="lb" id="lb" role="dialog" aria-modal="true" aria-label="Picture viewer" hidden>'
            '<figure><img alt=""><figcaption class="pix"></figcaption></figure>'
            '<button type="button" class="lb-btn lb-x pix" aria-label="Close">Close</button>'
            '<button type="button" class="lb-btn lb-prev pix" aria-label="Previous picture">&lt;</button>'
            '<button type="button" class="lb-btn lb-next pix" aria-label="Next picture">&gt;</button>'
            '<span class="lb-n pix" aria-live="polite"></span></div>'
            '</div>')
