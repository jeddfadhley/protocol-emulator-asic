"""tour.html: a scroll tour of the signed-off layout. A sticky stage pans and zooms over pixel-art stills
(docs/media/render/tour/, rendered on the home PC with the pemu-builds render-stills `tour` shot; every still
uses the same orthographic camera rotation, so each one is an exact zoom of the first). The text is plain HTML.
Positions: SRAMs and pins from the signed-off DEF (exact), logic blocks from docs/figures/v5-floorplan.json
(netlist matching, approximate). Areas from docs/figures/v5-area.json."""
import json
from html import escape

from components import DOCS, read_json

RUN = "https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016"
# The opening figure: the whole die with its layers lifted apart, a still of the exploded render (pemu-builds
# render-exploded, run 48658479969, from the signed-off GDS). When the animation is ready, put it at
# docs/media/render/exploded/chronium-layers-exploded.mp4, add it to ASSETS and swap the <img> in layers_figure() for a
# muted looping <video data-autoloop> with this still as its poster. Until then only the still ships.
LAYERS = "media/render/exploded/chronium-layers-exploded-2000.webp"
ASSETS = [f"media/render/tour/pemu-v5-tour{i}.webp" for i in range(7)] + [LAYERS] + [
    "figures/v5-floorplan.json", "figures/floorplan_v5.py"]
# Overlay colours: the chip's VGA palette (RGB222), picked to stand apart from the render's cyan, pink and orange.
COL = {"engine0": "#ffff55", "engine1": "#55ff55", "engine2": "#ff5555", "dma": "#ffff55",
       "mac": "#ffff55", "crc": "#55ff55", "line": "#ff5555", "spi": "#ffffff", "sram": "#ffffff", "pins": "#ffff55"}


def mm2(rows, *keys):
    return sum(rows[k]["area_mm2"] for k in keys), sum(rows[k]["percent"] for k in keys)


def stops():
    rows = {r["id"]: r for r in read_json(DOCS / "figures/v5-area.json")["bars"][0]["rows"]}
    a = lambda *k: f"{mm2(rows, *k)[0]:.3f} mm²"
    p = lambda *k: f"{mm2(rows, *k)[1]:.1f}%"
    chip = lambda key, label: f'<span class="chip" style="--c:{COL[key]}"></span>{label}'
    return [
        (0, [], "The whole block",
         "This is Chronium’s signed-off layout, drawn from the GDS file: one Tiny Tapeout block of 8 × 4 tiles, 1,724 × 711 µm, on IHP’s "
         "130 nm process. The metal layers are pulled apart so you can see them. Orange stripes and posts carry power, "
         "blue, pink and purple are signal wires, and the four pale blocks along the front are memories. "
         f"About {p('unused')} of the block is empty space or filler cells.",
         "Sign-off run 48342849016; layer heights exaggerated"),
        (1, ["pins"], "Pins",
         f"All 43 signal pins ({chip('pins', 'marked')}) enter along the back edge, within 191 µm of the corner. "
         "The block has no pads of its own: Tiny Tapeout’s multiplexer connects them to the chip’s pads.",
         "Pin positions: DEF (exact)"),
        (2, ["engine0", "engine1", "engine2"], "Three engines",
         f"Each engine runs its own program on its own pins. The squares show where the placer put each engine’s logic: "
         f"{chip('engine0', 'Engine 0')}, {chip('engine1', 'Engine 1')} and {chip('engine2', 'Engine 2')}, about "
         f"{a('engine0')} ({p('engine0')} of the block) each.",
         "Approximate: squares where one engine owns 40% of the cell area, from netlist matching"),
        (3, ["imem0", "imem1", "imem2"], "Program memories",
         f"Each engine reads its program from its own SRAM of 512 words × 16 bits ({chip('sram', 'outlined')}). "
         f"The three blocks are identical: {a('imem0')} each, {p('imem0', 'imem1', 'imem2')} of the block together.",
         "SRAM positions: DEF (exact)"),
        (4, ["pram", "dma"], "Packet RAM and DMA",
         f"The taller block is the packet RAM, 1,024 words × 16 bits ({a('pram')}). The three engines share it through "
         f"the DMA unit ({chip('dma', 'squares')}, {a('dma')}), which the placer put near the pins.",
         "SRAM: DEF (exact). DMA squares: approximate"),
        (5, ["mac", "crc", "line", "spi"], "Shared helpers",
         f"One {chip('mac', 'multiply-accumulate unit')} ({a('mac')}) serves all three engines. Each engine also has a "
         f"{chip('crc', 'CRC unit')} and a {chip('line', 'line decoder')} ({a('crc')} and {a('line')} in total). "
         f"The host loads programs through the {chip('spi', 'SPI port')} ({a('spi')}).",
         "Approximate: squares where one block owns 40% of the cell area"),
        (6, [], "Up close",
         "About 500 µm across. The orange straps carry power over two layers of signal wiring, and the posts under them "
         "take it down to the cells. "
         f"Shared glue logic and the clock tree take another {p('other')} of the block.",
         "Close-up of the signed-off GDS"),
    ]


def _proj(still, x, y, z=0.0):
    (ox, oy), (ax, ay), (bx, by), (cx, cy) = still["o"], still["x1000"], still["y1000"], still["z1"]
    return (ox + (ax - ox) * x / 1000 + (bx - ox) * y / 1000 + (cx - ox) * z,
            oy + (ay - oy) * x / 1000 + (by - oy) * y / 1000 + (cy - oy) * z)


def _poly(still, pts, z=0.0):
    return "M" + "L".join("%.2f %.2f" % _proj(still, x, y, z) for x, y in pts) + "Z"


def overlays(cam, plan):
    """One SVG group per stop, in the first still's pixel coordinates (die point -> pixel is affine)."""
    s0 = cam["stills"][0]
    sram_z = 0.30                       # SRAM block tops (render option sram_h=30 um, 1 BU = 100 um)
    macros = {m["id"]: m for m in plan["macros"]}
    grid = plan["map"]
    b = grid["bin_um"]
    def squares(key):
        k = str(grid["keys"].index(key))
        d = "".join(_poly(s0, [(ix * b, iy * b), ((ix + 1) * b, iy * b), ((ix + 1) * b, (iy + 1) * b), (ix * b, (iy + 1) * b)])
                    for iy, row in enumerate(grid["rows_from_y0"]) for ix, c in enumerate(row) if c == k)
        return f'<path class="sq" d="{d}" style="--c:{COL[key]}"/>'
    def sram(key):
        m = macros[key]
        return (f'<path class="box" d="{_poly(s0, [(m["x_um"], m["y_um"]), (m["x_um"] + m["w_um"], m["y_um"]), (m["x_um"] + m["w_um"], m["y_um"] + m["h_um"]), (m["x_um"], m["y_um"] + m["h_um"])], sram_z)}" '
                f'style="--c:{COL["sram"]}"/>')
    def pins():
        y = plan["die_um"][1]
        d = "".join(_poly(s0, [(x - 1.2, y - 9), (x + 1.2, y - 9), (x + 1.2, y), (x - 1.2, y)]) for x in plan["pins"]["x_um"])
        return f'<path class="sq pin" d="{d}" style="--c:{COL["pins"]}"/>'
    out = []
    for _, keys, *_ in stops():
        parts = [pins() if k == "pins" else sram(k) if k in macros else squares(k) for k in keys]
        out.append(f'<g class="ov">{"".join(parts)}</g>')
    return "".join(out)


def layers_figure():
    """"Chronium, layer by layer" in the site's window frame with the gradient title bar (vapor.css, .w95)."""
    return ('<figure class="w95 tour-layers" data-title="Chronium, layer by layer">'
            f'<img src="{LAYERS}" width="2000" height="1125" decoding="async" alt="The whole layout with its layers lifted apart: '
            'indigo active areas at the bottom, then polysilicon, lilac Metal1, pink Metal2, orange Metal3 and amber Metal4 on top">'
            '<figcaption>Chronium, layer by layer, rendered from the chip’s real layout (GDS). Bottom to top: active areas, '
            'polysilicon, then Metal1 to Metal4. Each layer is drawn as a flat sheet, and the gaps are added.</figcaption></figure>')


def tour_page(viewer):
    cam = read_json(DOCS / "media/render/tour/pemu-v5-tour.json")
    plan = read_json(DOCS / "figures/v5-floorplan.json")
    w, h = cam["w"], cam["h"]
    stills = [{"o": s["o"], "s": abs(complex(s["x1000"][0] - s["o"][0], s["x1000"][1] - s["o"][1]))} for s in cam["stills"]]
    imgs = "".join(f'<img class="still" data-k="{k}" src="media/render/tour/pemu-v5-tour{k}.webp" width="1280" height="960" '
                   f'alt="" loading="{"eager" if k == 0 else "lazy"}" decoding="async">' for k in range(len(stills)))
    steps = []
    for n, (k, keys, title, text, note) in enumerate(stops()):
        steps.append(f'<section class="step" data-still="{k}" data-ov="{1 if keys else 0}"><div class="card">'
                     f'<p class="n">{n + 1} / {len(stops())}</p><h2>{escape(title)}</h2><p>{text}</p>'
                     f'<img class="still-static" src="media/render/tour/pemu-v5-tour{k}.webp" width="1280" height="960" loading="lazy" '
                     f'alt="Pixel-art render of the layout: {escape(title.lower())}">'
                     f'<p class="src">{escape(note)}</p></div></section>')
    links = (f'<a href="figures/v5-area.json">Area data</a> · <a href="figures/measure_v5_area.py">Area script</a> · '
             f'<a href="figures/v5-floorplan.json">Block positions</a> · <a href="figures/floorplan_v5.py">Position script</a> · '
             f'<a href="{RUN}">Sign-off run</a>' + (' · <a href="viewer.html">3D layout viewer, GDS and OASIS</a>' if viewer else ''))
    config = json.dumps({"w": w, "h": h, "stills": stills}, separators=(",", ":"))
    return (
        '<div class="doc"><div class="doc-main"><header class="doc-head"><h1>Layout tour</h1>'
        '<p class="lead">Scroll through Chronium’s signed-off layout, from the whole block down to the wiring.</p></header>'
        f'{layers_figure()}</div></div>'
        '<script>document.documentElement.classList.add("tour-js")</script>'
        f'<div class="tour" id="tour"><div class="stage" aria-hidden="true"><div class="world" style="width:{w}px;height:{h}px">{imgs}'
        f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}"><rect class="dim" x="-2000" y="-2000" width="4400" height="4200"/>'
        f'{overlays(cam, plan)}</svg></div></div>'
        f'<div class="steps">{"".join(steps)}</div>'
        f'<script type="application/json" id="tour-cam">{config}</script></div>'
        '<div class="doc"><div class="doc-main tour-end"><p>Pixel-art renders of the signed-off GDS, with the layers pulled apart. '
        'SRAM and pin positions come from the routed DEF. Logic positions are approximate: synthesis flattened the design, '
        'so each cell is assigned to a block by tracing its signals, the same method as the area figures. '
        f'Areas are cell footprints from the GDS.</p><p>{links}</p></div></div>')
