"""Site figures and tables built from recorded inputs and verdicts."""
import json
from html import escape
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1]
ROOT = DOCS.parent
REPO = "https://github.com/jeddfadhley/protocol-emulator-asic"
# The revision containing the published results used throughout this report.
REV = "6053262"


def source(path, label):
    return f'<a href="{REPO}/blob/{REV}/{path}">{escape(label)}</a>'


def read_json(path):
    return json.loads(path.read_text())


def digital_path(changes, first, last, left, right, top, height):
    def x(t):
        return left + (right - left) * (t - first) / (last - first)

    path = [f"M{left} {top + (1 - changes[0][1]) * height}"]
    for clock, level in changes[1:]:
        path.append(f"H{x(clock):.2f}V{top + (1 - level) * height}")
    return " ".join(path) + f"H{right}"


def svg(width, height, title, content):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
            f'role="img" aria-label="{escape(title)}" font-family="Menlo,monospace" font-size="13" fill="#39454b">'
            f'<title>{escape(title)}</title><rect width="{width}" height="{height}" fill="white"/>{content}</svg>')


def uart_figure():
    data = read_json(DOCS / "media/src/traces.json")
    start, period = data["start"], data["cpb"]
    # The axis is relative to the start bit. Include the recorded idle level before it.
    first, last = start - period / 4, start + period * 10
    left, right = 73, 531
    plot = []
    for i, label in enumerate(["S", *range(8), "P"]):
        x = left + (right - left) * (start + period * i - first) / (last - first)
        plot.append(f'<path d="M{x:.2f} 33V184" stroke="#d4dadd" stroke-dasharray="3 4"/>'
                    f'<text x="{x + 15:.2f}" y="22">{label}</text>')
    for index, trace in enumerate(data["traces"][:2]):
        y = 53 + 77 * index
        color = ["#a73159", "#255e86"][index]
        edges = [(first, 1)] + [(t, j % 2) for j, t in enumerate(trace["edges"])]
        path = digital_path(edges, first, last, left, right, y, 30)
        plot.append(f'<text x="14" y="{y + 20}" font-weight="bold" fill="{color}">{trace["byte"]:#04x}</text>'
                    f'<path d="{path}" fill="none" stroke="{color}" stroke-width="3"/>')
    return svg(548, 192, "UART TX for bytes 50 and 45 hex, with eight data bits between start and stop",
               "".join(plot))


def playground():
    return f"""<div class="bench scope"><header><span class="signal-key"></span>UART transmit pin <small>Browser model</small></header>
<div class="bench-body"><form id="byte-form" hidden><label for="byte">Byte to send (hex)</label>
<div class="entry"><input id="byte" name="byte" value="45" required pattern="[0-9a-fA-F]{{2}}" maxlength="2"
title="Enter two hexadecimal digits, 00 to FF" spellcheck="false" autocomplete="off"><button>Run byte <span aria-hidden="true">→</span></button></div></form>
<div id="wave"><a href="figures/uart-comparison.svg">{uart_figure()}</a></div><output aria-live="polite" id="received"></output>
<noscript><p>Recorded UART traces at 432 clocks per bit. S is start and P is stop.
{source('docs/media/src/traces.json', 'Trace data')} · <a href="media/clips/playground-uart.mp4">Playground recording</a></p></noscript></div>
<footer><a href="playground/index.html#uart">Open the assembly editor →</a> {source('docs/playground/play.js', 'Example source')}</footer></div>"""


def maple_figure():
    frame = read_json(DOCS / "site/maple-frame.json")
    checksum = frame["fields"][-1]
    start, end = checksum["start"], checksum["end"]
    content = ""
    for i, (name, changes) in enumerate(frame["pins"].items()):
        color = ["#a73159", "#255e86"][i]
        top = 22 + 49 * i
        path = digital_path(changes, start, end, 70, 440, top, 20)
        content += (f'<text x="8" y="{top + 15}" fill="{color}">{name.upper()}</text>'
                    f'<path d="{path}" fill="none" stroke="{color}" stroke-width="2.4"/>')
    content += (f'<text x="70" y="120">{start:,}</text>'
                f'<text x="440" y="120" text-anchor="end">{end:,} clocks</text>')
    return svg(450, 134, f'Maple checksum byte {checksum["byte"]} on SDCKA and SDCKB', content)


def maple():
    program = (ROOT / "stranger/maple_bus/maple_tx.pasm").read_text()
    code = []
    excerpt = []
    for line in program.splitlines():
        op = line.partition(";")[0].strip()
        if not op or op.startswith(".") or op.endswith(":"):
            continue
        num = len(code)
        row = f'<span class="ins"><i>{num:02d}</i><code>{escape(op)}</code></span>'
        if op == "mov osr, crc":
            row = f'<mark>{row}</mark>'
        code.append(row)
        if num in (7, 16, 19, 26):
            excerpt.append(row)
    fields = read_json(DOCS / "site/maple-frame.json")["fields"]
    header, payload, check = (" ".join(f["byte"] for f in fields if f["field"] in kinds)
                              for kinds in ({"size", "source", "dest", "command"}, {"data"}, {"checksum"}))
    return f"""<div class="maple-pair">
<div class="scope"><header>Engine 0 program <small>{len(code)} instructions</small></header>
<div class="panel-pad"><p class="label">Host configuration</p><code class="config">crc_out=True, <mark>crc_poly=0x0100</mark></code>
<p class="label">Firmware excerpt · word address</p><div class="listing">{''.join(excerpt)}</div>
<p class="note">The two one-bit OUTs feed the CRC. The marked instruction copies the result into the output shift register.</p>
<details><summary>All {len(code)} instructions</summary><pre>{escape(program)}</pre></details></div>
<footer>{source('stranger/maple_bus/maple_tx.pasm', 'Assembly source')} · {source('stranger/maple_bus/attempt.py', 'Host configuration')}</footer></div>
<div class="scope"><header>Decoded frame 1 <small>Full-chip RTL</small></header>
<div class="panel-pad"><dl class="fields"><dt>Header</dt><dd>{header}</dd><dt>Payload</dt><dd>{payload}</dd>
<dt>Checksum</dt><dd><mark>{check}</mark></dd></dl><p class="label">Two pin levels during checksum {check}</p>
<a href="figures/maple-checksum.svg">{maple_figure()}</a>
</div><footer><a href="maple-frame.json">Decoded fields and pin samples</a></footer></div></div>"""


MODEL_JUDGE = "source: Judge with sigrok-cli built at the pinned commit"


def draw_summary():
    data = read_json(ROOT / "stranger/results2/results.json")
    protocols = data["drawn"]
    model = sum(data["ci"][name][MODEL_JUDGE]["verdict"] == "PASS" for name in protocols)
    rtl = sum(read_json(ROOT / f"stranger/results-rule8/test2/{name}.rtl.json")["verdict"] == "PASS" for name in protocols)
    return (f"Outside AI programmers wrote ten transmitters chosen by public draw after the hardware froze. "
            f"In pre-silicon tests, sigrok decoded **{model}/{len(protocols)} on the reference model**. The project’s decoder harness accepted "
            f"**{rtl}/{len(protocols)} through SPI in full-chip simulation**. "
            f"[Model verdicts]({REPO}/blob/{REV}/stranger/results2/results.md) · "
            f"[RTL verdicts]({REPO}/blob/{REV}/stranger/README.md#rule-8-reruns-on-the-rtl)")


def sync_summary(text):
    first, rest = text.split("<!-- draw-summary -->")
    _, last = rest.split("<!-- /draw-summary -->")
    return first + "<!-- draw-summary -->\n\n" + draw_summary() + "\n\n<!-- /draw-summary -->" + last


def draw_results():
    names = {"sle44xx": "SLE44xx", "em4305": "EM4305", "ir_sirc": "Sony SIRC", "ir_rc6": "RC-6",
             "tdm_audio": "TDM audio", "t55xx": "T55xx", "maple_bus": "Maple Bus", "xy2-100": "XY2-100",
             "flexray": "FlexRay", "dsi": "DSI", "swim": "SWIM", "cec": "CEC", "aud": "AUD",
             "lfast": "LFAST", "seven_segment": "Seven-segment", "usb_power_delivery": "USB Power Delivery",
             "morse": "Morse", "rc_encode": "RC encode", "sda2506": "SDA2506", "microwire": "Microwire"}
    tables = []
    repeated = []
    for number, result_dir in ((2, "results2"), (1, "results")):
        data = read_json(ROOT / f"stranger/{result_dir}/results.json")
        body = []
        for name in data["drawn"]:
            path = f"stranger/results-rule8/test{number}/{name}.rtl.json"
            chip = read_json(ROOT / path)
            judge = data["ci"].get(name, {}).get(MODEL_JUDGE)
            model = judge["verdict"].capitalize() if judge else "Ungraded"
            status = chip["verdict"].capitalize()
            style = "fail" if status == "Fail" else "pass"
            if number == 1:
                again = f"stranger/results-rule8/v5run/{name}.rtl.json"
                repeated.append(source(again, f"{names[name]} · {read_json(ROOT / again)['verdict'].capitalize()}"))
            body.append(f'<tr><th scope="row">{names[name]}</th><td>{source(f"stranger/{result_dir}/results.md", model)}</td>'
                        f'<td class="{style}">{source(path, status)}</td></tr>')
        table = (f'<table class="verdicts"><caption>Draw {number} · original programs</caption><thead><tr><th scope="col">Protocol</th><th scope="col">Model<br>sigrok-cli</th>'
                 '<th scope="col">RTL / SPI<br>project harness</th></tr></thead><tbody>' + "".join(body) + '</tbody></table>')
        tables.append(table)
    return (tables[0] + '<details class="other-draw"><summary>First draw · ten additional transmitters</summary>'
            '<p>Across the two draws, the RTL harness accepted 18 of 20. LFAST also exhausted its transmit FIFO. '
            'SWIM was ungraded in the original model draw after a harness error. Its unchanged program subsequently passed '
            'sigrok after the harness was repaired. The table keeps its official model grade. '
            + source("stranger/README.md#follow-up-2026-12-07-swim-judged-after-fixing-a-harness-bug", "SWIM follow-up")
            + ' · ' + source("stranger/rule8-verdicts.txt", "All RTL verdicts") + '.</p>' + tables[1]
            + '<p>A separate set of ten programs written for the same first-draw protocols passed all ten RTL checks on v5, '
            'including a different LFAST transmitter. These attempts are outside the 18/20 total. '
            + source("stranger/README.md#the-same-draw-on-v5-separate-run", "Separate model grades")
            + ' · ' + source("stranger/rule8-verdicts.txt", "Ten separate RTL verdicts") + '.</p><ul class="repeat-verdicts">'
            + "".join(f"<li>{item}</li>" for item in repeated) + "</ul></details>")


def area(viewer):
    data = read_json(DOCS / "figures/v5-area.json")
    tile, route = data["tile"], data["routing"]
    rounding_um2 = data["checks"]["nominal_minus_measured_nm2"] / 1_000_000
    chart = (DOCS / "figures/v5-area.svg").read_text()
    layout_link = ' · <a href="viewer.html">3D layout viewer</a>' if viewer else ''
    return (f'<figure class="area">{chart}<figcaption>'
            f'<p>Both bars cover the same {tile["width_um"]:,.3f} × {tile["height_um"]:,.3f} µm tile '
            f'({tile["area_mm2"]:.10f} mm²). Multiplying the rounded dimensions of 1,724 × 711 µm gives '
            f'{rounding_um2:,.4f} µm² more. Unused area includes empty space and filler, decap and tap cells.</p>'
            '<p>Synthesis replaced the logic gates’ hierarchical instance names with numbers. The first bar uses '
            'surviving signal names and circuit connections to assign logic to blocks. '
            'Other glue includes shared logic and cells without an identifiable owner.</p>'
            f'<p>Detailed routing used {route["wirelength_um"]:,} µm of wire and {route["vias"]:,} vias. '
            'The sign-off metrics give no percentage of routing tracks used.</p>'
            '<p><a href="figures/v5-area.svg">Full-size figure</a> · <a href="figures/v5-area.json">Area data (JSON)</a> · '
            '<a href="figures/measure_v5_area.py">Measurement script</a> · '
            f'<a href="figures/v5-block-diagram.svg">Hardware block diagram</a>{layout_link}</p></figcaption></figure>')
