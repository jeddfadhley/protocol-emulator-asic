"""tour.html: a scroll tour of the signed-off layout. A sticky stage pans and zooms over pixel-art stills
(docs/media/render/tour/, rendered on the home PC with the pemu-builds render-stills `tour` shot; every still
uses the same orthographic camera rotation, so each one is an exact zoom of the first). The text is plain HTML.
Positions: SRAMs and pins from the signed-off DEF (exact), logic blocks from docs/figures/v5-floorplan.json
(netlist matching, approximate). Areas from docs/figures/v5-area.json."""
import json
from html import escape

from components import DOCS, REPO, REV, read_json
from sitenums import N

RUN = "https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016"
ASSETS = [f"media/render/tour/pemu-v5-tour{i}.webp" for i in range(7)] + [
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
    # Owner OK, 20 Dec: every stop says what the part lets a program do. The last field is its record, as a small link.
    rec = lambda path, label: f'<a href="{REPO}/blob/{REV}/{path}">{label}</a>'
    return [
        (0, [], "The whole block",
         "This is Chronium, with its metal layers pulled apart. Orange carries power, and blue, pink and purple carry signals. "
         "<b>How do you teach it a new protocol?</b> Keep scrolling.",
         f'<a href="{RUN}">Sign-off run</a>'),
        (1, ["pins"], "Pins",
         f"Signals enter and leave along this edge ({chip('pins', 'marked')}). A program has 20 protocol pins to choose from. "
         "<b>Each new protocol picks the ones it needs</b>, so nothing on the chip gets rewired.",
         rec("docs/info.md", "The pins")),
        (2, ["engine0", "engine1", "engine2"], "Three engines",
         f"{chip('engine0', 'Engine 0')}, {chip('engine1', 'Engine 1')} and {chip('engine2', 'Engine 2')} each run their own program. "
         "<b>On an FPGA, I reloaded one 20 times</b> while the other two kept sending UART and SPI.",
         rec("test/board/2026-12-14-lab/swap3/README.md", "The reload test")),
        (3, ["imem0", "imem1", "imem2"], "Program memories",
         f"<b>This is where a new protocol goes.</b> Each engine has its own memory ({chip('sram', 'outlined')}) with room for 512 instructions. "
         "Load different ones and it speaks something else.",
         '<a href="results.html#invented">30 protocols it had never seen</a>'),
        (4, ["pram", "dma"], "Packet RAM and DMA",
         f"Whole messages wait in the taller memory, and the DMA unit ({chip('dma', 'squares')}) hands them out, so an engine needn’t ask the host for each word. "
         f"<b>Fed this way, {N['round8']} earlier open-book programs worked on the FPGA</b>, against {N['round6'].split()[0]}, {N['round7c'].split()[0]} and {N['round7d'].split()[0]} fed word by word in Rounds 6, 7c and 7d.",
         '<a href="results.html#board-rounds">The board tests</a>'),
        (5, ["mac", "crc", "line", "spi"], "Helpers",
         f"Each engine has a {chip('crc', 'CRC unit')} for checksums. <b>An AI agent used one to do XOR</b>, which Chronium has no instruction for. "
         f"There’s also a {chip('mac', 'multiplier')}, {chip('line', 'line decoders')} and the {chip('spi', 'SPI port')} that loads programs.",
         '<a href="writeup.html#a-checksum-it-has-no-instruction-for">How the agent did it</a>'),
        (6, [], "Up close",
         "You’re looking at about half a millimetre. The orange straps bring power down to the cells. "
         "<b>None of this changes when you load a new protocol.</b>",
         '<a href="playground/index.html">Load one yourself</a>'),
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
                     f'<p class="src">{note}</p></div></section>')
    links = (f'<a href="figures/v5-area.json">Area data</a> · <a href="figures/measure_v5_area.py">Area script</a> · '
             f'<a href="figures/v5-floorplan.json">Block positions</a> · <a href="figures/floorplan_v5.py">Position script</a> · '
             f'<a href="{RUN}">Sign-off run</a>' + (' · <a href="viewer.html">3D layout viewer, GDS and OASIS</a>' if viewer else ''))
    config = json.dumps({"w": w, "h": h, "stills": stills}, separators=(",", ":"))
    return (
        '<div class="doc"><div class="doc-main"><header class="doc-head"><h1>Layout tour</h1>'
        '<p class="lead">Scroll through the signed-off layout to see what each part lets a program do. No chip has been made yet.</p></header></div></div>'
        '<script>document.documentElement.classList.add("tour-js")</script>'
        f'<div class="tour" id="tour"><div class="stage" aria-hidden="true"><div class="world" style="width:{w}px;height:{h}px">{imgs}'
        f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}"><rect class="dim" x="-2000" y="-2000" width="4400" height="4200"/>'
        f'{overlays(cam, plan)}</svg></div></div>'
        f'<div class="steps">{"".join(steps)}</div>'
        f'<script type="application/json" id="tour-cam">{config}</script></div>'
        '<div class="doc"><div class="doc-main tour-end"><p>Pixel-art renders of the signed-off GDS, with the layers pulled apart and their heights exaggerated. '
        'SRAM and pin positions come from the routed DEF. Logic positions are approximate: synthesis flattened the design, '
        'so each cell is assigned to a block by tracing its signals, the same method as the area figures. A square is coloured where one block owns 40% of its cell area. '
        f'Areas are cell footprints from the GDS.</p><p>{links}</p><p>Just for fun: <a href="art.html">the chip as vaporwave art</a>.</p>'
        '<p class="next-page"><a href="playground/index.html">Next: playground <span aria-hidden="true">→</span></a></p></div></div>')
