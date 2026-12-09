"""Site pages in the Chronium layout: landing, Results, Verification, Demos and Write-up.

Headline numbers come from sitenums.py (one set for every page). Long prose comes from docs/writeup.md,
which is rendered whole on the Write-up page. Text written here is kept short.
"""
import json
import re
from html import escape

from components import REPO, draw_results, maple, maple_figure, playground, source, sync_summary
from sitenums import run, t

BRIDGE_REV = "0d698c6b"  # branch bridge; TODO-LOCK: the shipping commit once the bridge is merged.


def bridge_source(path, label):
    return f'<a href="{REPO}/blob/{BRIDGE_REV}/{path}">{escape(label)}</a>'


def labelled(cells, headers):
    """Table cells with data-label, so narrow screens can show each row as a card."""
    return "".join(f'<td data-label="{h}">{c}</td>' for c, h in zip(cells, headers))


def chapter(anchor, heading, body, sub="", label=""):
    return (f'<section class="chapter" id="{anchor}">' + (f'<p class="label">{label}</p>' if label else '')
            + f'<h2>{heading}</h2>' + (f'<p class="sub">{sub}</p>' if sub else '') + f'<div class="body">{body}</div></section>')


def title(heading, intro=""):
    return f'<header class="extra-title"><h1>{heading}</h1>' + (f'<p class="intro">{intro}</p>' if intro else '') + '</header>'


def toc(items):
    """In-page contents list so each page can be scanned before it is read."""
    return ('<nav class="toc" aria-label="On this page"><p>On this page</p><ol>'
            + "".join(f'<li><a href="#{a}">{h}</a></li>' for a, h in items) + '</ol></nav>')


def next_page(url, label):
    return f'<p class="next-page"><a href="{url}">Next: {escape(label)} <span aria-hidden="true">→</span></a></p>'


# ---------------------------------------------------------------- landing

def hero():
    return f'''<div class="hero"><div class="hero-text"><h1 class="pix">Chronium</h1>
<p class="desc">A programmable protocol chip in which data can decide whether a pin changes, but not when.</p>
<p class="lede">Three engines run short programs that set and sample pins on counted clock ticks. Every protocol is firmware loaded over SPI. A proof by induction on the whole chip shows that, for the same program and host accesses, changing the data never moves an edge on any of the {t("pad-outputs")} protocol outputs.</p>
<p class="lede">Tiny Tapeout, IHP 130 nm, {t("tile")}. No silicon exists yet: every result on this site comes from simulation, formal proof or layout analysis.</p>
<p class="hero-actions"><a class="btn" href="writeup.html">Read the write-up</a>
<a href="playground/index.html">Open the playground</a></p></div>
<figure class="screen media"><video data-autoloop data-frames="60" muted loop playsinline controls preload="auto" width="640" height="480"
poster="media/video/synthwave-poster.png" aria-label="Chip video: a car on a road toward a striped sun over a moving grid" src="media/video/synthwave.mp4"></video>
<figcaption class="cap">{t("hero-video", "The chip’s VGA output, recorded from the browser model (60 frames, engines 0, 1 and 2). One frame takes about 1.2 s to simulate, so this is a recording, not a live render.")}
<a href="demos.html#video">How it is made</a></figcaption></figure></div>'''


def stats():
    return f'''<dl class="stats">
<div><dt>protocol outputs covered by the pad-timing proof: data can suppress an edge but never move it, for runs of any length. <a href="verification.html#timing-proof">The proof</a></dt><dd>{t("pad-outputs")}</dd></div>
<div><dt>setup margin of the routed tile, signed off at {t("signoff-clock")} (slow corner). The chip runs at {t("run-clock")}. {run("signoff-run", "Sign-off run")}</dt><dd>{t("signoff-slack")}</dd></div>
<div><dt>protocols drawn at random after the hardware froze, written from the manual by outside AI programmers, accepted on the simulated chip through SPI. <a href="results.html">Results</a></dt><dd>{t("draw-total")}</dd></div></dl>'''


def timing_demo():
    return (playground() + '<p>This is one program and two bytes. The same property is proven for every program and all '
            f'{t("pad-outputs")} protocol outputs, under stated conditions. '
            '<a href="verification.html#timing-proof">The proof, its conditions and its limits</a></p>')


SIGROK = ("sw/pemu/independent.py#L716-L744", "sigrok checks")
REQUIRED = [
    # (protocol, programs, checked by, status, evidence links; "@" marks a page on this site)
    ("UART", "<code>uart_tx</code> 6, <code>uart_rx</code> 11", "Bounded proofs against the protocol; sigrok decoder; chip tests over SPI",
     "Done in simulation", [("sw/programs/uart_tx.pasm", "Program"), ("formal/prog/uart_tx_spec.v", "Proof"), SIGROK]),
    ("SPI controller", "<code>spi_master</code> 4", "Bounded proof; sigrok decoder", "Done in simulation",
     [("sw/programs/spi_master.pasm", "Program"), ("formal/prog/spi_master_spec.v", "Proof"), SIGROK]),
    ("SPI device", "<code>spi_device</code> 19", "sigrok decoder; chip tests", "Done in simulation",
     [("sw/programs/spi_device.pasm", "Program"), SIGROK]),
    ("I2C controller", "<code>i2c_master</code> 27", "Bounded proof; sigrok decoder. Clock stretching and timeout. No I2C target program.",
     "Done in simulation", [("sw/programs/i2c_master.pasm", "Program"), ("formal/prog/i2c_master_spec.v", "Proof"), SIGROK]),
    ("USB low speed", "<code>usb_ls_tx</code> 8, <code>usb_ls_rx</code> 10", "sigrok USB decoders (transmit and sniffer)",
     "Simulation; not yet tried with a real host",
     [("sw/programs/usb_ls_tx.pasm", "Program"), ("sw/tests/test_usb.py", "Tests"), ("@reference.html#usb-low-speed-device", "Device firmware")]),
    ("USB full speed", "<code>usb_fs_rx</code> 36", "Receive only, using the line decoder (NRZI, unstuffing, clock recovery)",
     "Simulation; receive only", [("sw/programs/usb_fs_rx.pasm", "Program"), ("sw/tests/test_usb.py", "Tests")]),
    ("Ethernet 10BASE-T", "<code>eth_tx_fcs</code> 31, <code>eth_rx_fcs</code> 28",
     "Frame check sequence (CRC-32) made and checked on the chip; <code>eth_tx</code> has a bounded proof",
     "Simulation; not yet tried on a real network",
     [("sw/programs/eth_tx_fcs.pasm", "Program"), ("sw/tests/test_eth.py", "Tests"), ("@ethernet.html", "Notes")]),
    ("CAN 2.0A", "<code>can_tx</code> 21, <code>can_rx_line</code> 42", "sigrok decoder; the receiver acknowledges valid frames",
     "Done in simulation", [("sw/programs/can_rx_line.pasm", "Program"), SIGROK]),
]


def required_protocols():
    rows = []
    for name, programs, checked, status, links in REQUIRED:
        ev = " · ".join(f'<a href="{p[1:]}">{escape(label)}</a>' if p.startswith("@") else source(p, label) for p, label in links)
        rows.append(f'<tr><th scope="row">{name}</th>'
                    + labelled([programs, checked, status, ev], ["Programs (instructions)", "Checked by", "Status", "Evidence"]) + '</tr>')
    return ('<div class="card tw"><table class="protocols stack"><caption>The brief asks for UART, SPI and I2C first, then USB and '
            'Ethernet. Instruction counts are assembled program sizes.</caption><thead><tr>'
            '<th scope="col">Protocol</th><th scope="col">Programs (instructions)</th><th scope="col">Checked by</th>'
            '<th scope="col">Status</th><th scope="col">Evidence</th></tr></thead><tbody>' + "".join(rows) + '</tbody></table></div>'
            f'<p>The chip has no fixed protocol blocks. Any three programs run at once, one per engine. '
            f'{t("protocols")} protocols ship as firmware of 2 to 64 instructions. '
            '<a href="new-protocols.html">All programs and their sizes</a></p>')


def bridge_thumb():
    return ('<svg viewBox="0 0 400 150" role="img" aria-label="Diagram: DMX512 into engine 0, through packet RAM to engine 1, WS2812 out" '
            'font-family="ui-monospace,Menlo,monospace" font-size="14" fill="#E9E7EC"><rect width="400" height="150" fill="#1C1920"/>'
            '<rect x="96" y="50" width="76" height="50" fill="none" stroke="#ABA6B2" stroke-width="1.5"/>'
            '<rect x="228" y="50" width="76" height="50" fill="none" stroke="#ABA6B2" stroke-width="1.5"/>'
            '<text x="134" y="80" text-anchor="middle">engine 0</text><text x="266" y="80" text-anchor="middle">engine 1</text>'
            '<path d="M14 75H92M176 75H224M308 75H386" stroke="#FFAA55" stroke-width="3"/>'
            '<text x="14" y="62">DMX512</text><text x="386" y="62" text-anchor="end">WS2812</text>'
            '<text x="200" y="124" text-anchor="middle" fill="#ABA6B2">packet RAM</text></svg>')


def demo_cards():
    return f'''<div class="grid2 cards">
<article class="demo"><a class="thumb" href="demos.html#video" tabindex="-1" aria-hidden="true"><img class="pixel" width="640" height="480" src="media/video/synthwave-poster.png" alt=""></a>
<h3><a href="demos.html#video">Video</a></h3><p>{t("demo-video", "640 × 480 VGA with 64 colours from three engines. The chip has no video hardware.")}</p></article>
<article class="demo"><a class="thumb" href="demos.html#bridge" tabindex="-1" aria-hidden="true">{bridge_thumb()}</a>
<h3><a href="demos.html#bridge">Bridge</a></h3><p>DMX512 in, WS2812 out, with no host after setup. The latency window was predicted from tick counts: {t("bridge-window")} at {t("run-clock")}.</p></article>
<article class="demo"><a class="thumb" href="demos.html#audio" tabindex="-1" aria-hidden="true"><img src="figures/v5-band.svg" width="800" height="300" alt=""></a>
<h3><a href="demos.html#audio">Audio</a></h3><p>Three engines play a band on ten pins. The drum noise comes from a CRC unit.</p></article>
<article class="demo"><a class="thumb" href="results.html#maple-bus" tabindex="-1" aria-hidden="true">{maple_figure()}</a>
<h3><a href="results.html#maple-bus">A protocol it was not designed for</a></h3><p>Maple Bus, written from the manual by an outside AI programmer. It computes an XOR checksum with the CRC unit.</p></article></div>'''


def short_limits():
    return '''<ul class="limits"><li>No silicon. Nothing here is a measurement on a manufactured chip, and the design has not yet run on an FPGA board.</li>
<li>The blind draws tested transmitters in simulation. Receivers and real devices are not yet measured.</li>
<li>The timing proof covers digital RTL edges. Clock-to-pad delay and glitches on the routed chip are outside it.</li>
<li>Host traffic, other engines and RAM contention can change timing; the manual states the rules.</li>
<li>AI tools wrote the code, tests and documents. <a href="ai-usage.html">How they were used and checked</a></li></ul>
<p><a href="verification.html#limits">All limits</a></p>'''


# Old links into the former single long page. index.html sends these hashes to their new pages.
OLD_ANCHORS = {
    "evidence": "verification.html", "verification": "verification.html", "reproduce": "verification.html#reproduce",
    "limits-and-reproduction": "verification.html#reproduce", "the-timing-guarantee": "verification.html#timing-proof",
    "protocol-draw-results": "results.html", "maple-bus": "results.html#maple-bus",
    "hardware-and-area": "reference.html#hardware-and-area", "serial-playground": "#timing",
}


def landing():
    redirects = ('<script>(function(){var m=' + json.dumps(OLD_ANCHORS) + ',h=location.hash.slice(1);'
                 'if(m[h])location.replace(m[h]);})();</script>')
    return (redirects + hero() + stats()
            + chapter("timing", "Edge times follow from the program", timing_demo(), "Change byte B and compare the two traces.", "01 Timing")
            + chapter("protocols", "The protocols the brief asks for", required_protocols(), "", "02 Protocols")
            + chapter("demos", "Four programs on the same engines", demo_cards(), "Each one is firmware only.", "03 Demos")
            + chapter("limits", "What is not shown", short_limits(), "", "04 Limits")
            + next_page("writeup.html", "the write-up"))


# ---------------------------------------------------------------- verification

def evidence_rows():
    return [
        ("Pad-timing proof (induction)",
         f"Two whole chips compared at their output pads. On {t('pad-outputs')} protocol outputs, data can suppress an edge "
         f"but not move it, for runs of any length. {t('pad-neg')} negative checks must each produce a counterexample.",
         "Clock-to-pad delay and glitches on the routed chip; the SPI MISO pin; the memories.", run("pad-run", "CI run")),
        ("Firmware proofs (bounded)",
         f"{t('firmware-proofs')} shipped programs (UART, SPI, I2C, Ethernet, WS2812, IrDA, SENT) produce exactly the "
         "line their protocol requires, for any data. Planted program bugs are caught.",
         "Runs longer than one or two frames; other programs.", source("formal/prog/run.sh", "Runner")),
        ("Lockstep against the model",
         f"RTL equals the Python model on every clock: {t('seeds')} seeds in CI and {t('coverage')} named coverage conditions "
         f"that must each be hit. A long run covered {t('long-clocks')} random clocks.",
         "A mistake shared by the model and the RTL; the SPI interface.", run("long-run", "Long run")),
        ("Chip tests over SPI",
         f"{t('chip-tests')} tests run real firmware on the whole chip through the SPI pins against separately written device models.",
         "The device models are the project’s own.", source("test/test.py", "Tests")),
        ("Mutation testing", f"{t('mutants')} planted RTL bugs are caught by the tests.",
         "Bugs written by the same authors as the tests.", source("test/mutate.py", "Mutants")),
        ("Gates equal RTL", f"Sequential equivalence of the signed-off netlist and the RTL: {t('eq-points')} comparison points, none different.",
         "Delays. The SRAMs are black boxes.", run("eq-run", "CI run")),
        ("Gate-level simulation", f"Maple Bus: the functional gate-level trace matched the RTL for all {t('gl-clocks')} clocks.",
         "Timed (SDF) behaviour; other programs.", source("stranger/results-rule8/test2/maple_bus.gl.json", "Result")),
        ("Blind protocol draws (sigrok)",
         f"{t('draw-total')} accepted through SPI in full-chip simulation across two draws.",
         "Receivers, physical pins and real devices.", '<a href="results.html">Results</a>'),
        ("Tests written from the specification",
         f"An outside agent wrote {t('outside-tests')} tests without seeing the code. The RTL passed {t('outside-pass')} "
         f"and failed {t('outside-fail')}; all failures test register behaviour that was changed on purpose.",
         "Areas the specification does not describe.", source("docs/verification.md", "Records")),
        ("Layout sign-off", f"Setup and hold met at {t('signoff-clock')} on the routed tile; slow-corner setup margin "
         f"{t('signoff-slack')}. Firmware and documents assume {t('run-clock')}.", "Measurement on silicon.", run("signoff-run", "gds run")),
    ]


def evidence_table():
    body = "".join(f'<tr><th scope="row">{m}</th>' + labelled([shows, gap, link], ["Shows", "Does not cover", "Record"]) + '</tr>'
                   for m, shows, gap, link in evidence_rows())
    return ('<div class="card tw"><table class="evidence stack"><thead><tr><th scope="col">Method</th><th scope="col">Shows</th>'
            '<th scope="col">Does not cover</th><th scope="col">Record</th></tr></thead><tbody>' + body + '</tbody></table></div>')


def timing_proof():
    return f'''<p>The proof compares two copies of the whole three-engine chip at their output ports, with both clock edges modelled.
For each of the {t("pad-outputs")} protocol outputs it establishes one set of permitted clock edges for runs of any length. A pin can change only within that set, in either run. Data can leave a pin at its current level; it cannot add or move an edge.</p>
<div class="collapsibles"><details><summary>What the two runs share</summary><p>Both start in reset. The instruction words, and the addresses, strobes and clocks of host register accesses, match. Host data must match on writes to the control and engine configuration registers; other payloads may differ. Theorem P allows any program whose control decisions agree in both runs. Theorem C restricts the program so that matching environmental answers suffice. {source("formal/ni_pad.v", "Matched inputs")} · {source("formal/ni_pad_lib.v", "Conditions for P and C")}</p></details>
<details><summary>How it is checked</summary><p>By k-induction, so the result holds for runs of any length. {t("pad-neg")} negative checks each weaken one assumption or plant one fault, and every one must produce a counterexample. {source("formal/ni_pad_sanity.sh", "Negative checks")} · {source("formal/ni_pad_chip.vh", "Pin assertions")}</p></details>
<details><summary>What it does not cover</summary><p>Wire and gate delays and glitches on the routed chip; inputs that change near a clock edge; the SPI MISO pin; the memories, which are cut. Arbitrary changes in host traffic, other engines’ activity or RAM contention can change timing; the manual states those rules. <a href="isa.html#2-engines">Engine timing</a></p></details></div>
<p>Run it with <code>bash formal/ni_pad.sh</code> from the repository root. {run("pad-run", "Recorded run")}</p>'''


REPRODUCE = """```sh
./reproduce.sh                                  # quick suite, 40 random seeds
(cd sw && python -m pytest -q tests)            # model, assembler, firmware
(cd test && make TB=core COSIM_SEEDS=150 COSIM_CYCLES=3000)   # lockstep
(cd test && make)                               # chip tests over SPI
bash formal/ni_pad.sh                           # pad-timing proof
formal/prog/run.sh                              # firmware proofs
python3 test/stranger_rtl.py test1 test2        # blind draws on the RTL
```"""


def verification_limits():
    return f'''<ul class="limits"><li>No silicon, and the design has not yet run on an FPGA board. The bitstream builds in CI.</li>
<li>{t("gl-timed", "No complete timed (SDF) gate-level run of this chip is recorded yet.")}</li>
<li>The blind draws tested transmitters in simulation. Receivers, physical pin captures and real devices are not measured. {source("stranger/RECEIVE-PLAN.md", "Receive-test plan")}</li>
<li>Through SPI, one register write takes about {t("spi-write-clocks")} clocks, so programs that need data faster than that fail (FlexRay, LFAST). <a href="results.html#why-two-fail">Analysis</a></li>
<li>The lockstep test is only as good as the model, which was written from the same specification.</li></ul>'''


def verification_page(render):
    return (title("Verification", "How the chip was checked, what each check shows, and what it does not. Every row links to its record.")
            + toc([("evidence", "What each check shows"), ("timing-proof", "The pad-timing proof"),
                   ("reproduce", "Reproduce"), ("limits", "Limits")])
            + chapter("evidence", "What each check shows", evidence_table())
            + chapter("timing-proof", "The pad-timing proof", timing_proof())
            + chapter("reproduce", "Reproduce", render("From the repository root, with the toolchain installed "
                      "or in the dev container:\n\n" + REPRODUCE)
                      + '<p>' + source("docs/verification.md", "Full verification records") + '</p>')
            + chapter("limits", "Limits", verification_limits())
            + next_page("results.html", "blind protocol results"))


# ---------------------------------------------------------------- results

def results_page():
    rules = f'''<p>After the hardware and the rules were frozen, a public random beacon chose protocols from the sigrok decoder catalogue. Each went to a fresh AI programmer with the manual, examples, assembler, model and the target decoder, and with no project history or human help. The host could load firmware and supply data; the firmware had to do the protocol work. {source("stranger/README.md", "Draw rules and transcripts")} · {source("stranger/prompt.txt", "Agent instructions")}</p>
<p>Each program was judged twice: by sigrok-cli on the reference model’s pins, and by the sigrok decoder on the pins of the full simulated chip, with the unchanged host program writing through the chip’s SPI port at its fastest specified rate. {run("draw-run", "RTL workflow run")}</p>'''
    tally = f'''<dl class="scoreline"><div><dt>both draws, accepted through SPI on the simulated chip</dt><dd>{t("draw-total")}</dd></div>
<div><dt>second draw, decoded on the reference model</dt><dd>{t("draw2-model")}</dd></div>
<div><dt>second draw, accepted through SPI</dt><dd>{t("draw2-rtl")}</dd></div></dl>'''
    fail = f'''<p>FlexRay and LFAST both pass on the reference model and fail on the simulated chip for the same reason. The FlexRay transmitter consumes one byte every {t("flexray-clocks")} clocks. The model bench can write in one clock; a write through the SPI port takes about {t("spi-write-clocks")} clocks. The FIFO empties mid-frame before the host can refill it. The limit is the host’s data rate through SPI, not the engine. {source("test/stranger_slowhost.py", "Host-rate experiment")}</p>'''
    maple_text = '''<p>Maple uses two wires. Each takes a turn carrying a bit while the other signals when to read it. The frame ends with the exclusive-or (XOR) of its header and payload bytes. The chip has no XOR instruction. The programmer set the CRC polynomial to x⁸ + 1, so shifting the bytes through the checksum unit computes their XOR.</p>'''
    maple_after = f'''<p>The decoder recovered 24 of 24 payload bytes across six frames with no warnings. The functional gate-level trace matched the RTL for all {t("gl-clocks")} clocks. {source("stranger/results-rule8/test2/maple_bus.rtl.json", "RTL result")} · {source("stranger/maple_bus/NOTES.md", "Programmer’s notes")}</p>'''
    return (title("Blind protocol results", "Protocols the chip was not designed for, chosen at random after the hardware "
                  "froze and written from the manual alone.")
            + toc([("how-the-draw-worked", "How the draw worked"), ("verdicts", "Verdicts"),
                   ("why-two-fail", "Why two fail"), ("maple-bus", "Worked example: Maple Bus")])
            + chapter("how-the-draw-worked", "How the draw worked", rules)
            + chapter("verdicts", "Verdicts", tally + draw_results())
            + chapter("why-two-fail", "Why two fail", fail)
            + chapter("maple-bus", "Worked example: Maple Bus", maple_text + maple() + maple_after)
            + next_page("demos.html", "demos"))


# ---------------------------------------------------------------- demos

def demos_page():
    video = f'''<figure class="screen media wide"><video data-frames="60" muted loop playsinline controls preload="metadata" width="640" height="480"
poster="media/video/synthwave-poster.png" aria-label="Chip video: a car on a road toward a striped sun over a moving grid" src="media/video/synthwave.mp4"></video></figure>
<p>{t("demo-video-long", "640 × 480 VGA with 64 colours. Engine 0 makes the sync pulses, engine 1 draws the sky, sun and road from packet RAM, and engine 2 draws the car in black over them.")} The chip has no video hardware. This is recorded from the browser model; one frame takes about 1.2 s to simulate.</p>
<p><a href="playground/index.html#vga">VGA example in the playground</a> · {source("sw/programs/vga_sync.pasm", "vga_sync.pasm")} · {source("sw/tests/test_vga.py", "Frame checks")}</p>'''
    bridge = f'''<p>Engine 0 receives DMX512 lighting data at full clock speed. Engine 1 drives a WS2812 LED strip. The kept channels pass between them through the packet RAM, and after setup the host does nothing. Because both programs run on counted ticks, the delay can be calculated before it is measured.</p>
<dl class="scoreline"><div><dt>predicted window, last kept DMX slot to first WS2812 edge</dt><dd>{t("bridge-window")}</dd></div>
<div><dt>the same window at {t("run-clock")}</dt><dd>{t("bridge-us")}</dd></div>
<div><dt>random model frames, all inside the window</dt><dd>{t("bridge-frames")}</dd></div></dl>
<p>The RTL matches the model clock for clock, and the gate-level run at the typical corner passes. {t("bridge-board", "The board measurement is still to do.")}</p>
<p>{bridge_source("docs/bridge.md", "How it works and how it was measured")} · {bridge_source("sw/programs/dmx_bridge_rx.pasm", "dmx_bridge_rx.pasm")} · {bridge_source("sw/programs/ws2812_bridge.pasm", "ws2812_bridge.pasm")} · {bridge_source("test/test_bridge_rtl.py", "RTL test")}</p>'''
    audio = f'''<div class="media"><audio controls preload="metadata" aria-label="Smooth Grooves" src="media/audio/smooth-grooves-band.mp3"></audio></div>
<p>The eight bars of <i>Smooth Grooves</i>, rendered from the reference model’s output pins: chords on engine 0; melody, bass and counter-melody on engine 1; drums on engine 2. The drum noise comes from engine 2’s CRC unit. Ten pins, one resistor each, drive one speaker. Simulation only.</p>
<p><a href="listen.html">Piano roll and pin scope</a> · {source("docs/band.md", "Arrangement and measurements")}</p>'''
    play = '''<p>The assembly editor runs the reference model in the browser. Edit a program, run it, and see each pin edge and the tick it lands on. Examples include UART, VGA and the band.</p>
<p><a class="btn" href="playground/index.html">Open the playground</a></p>'''
    return (title("Demos", "Programs you can watch or hear. Each is firmware only.")
            + toc([("video", "Video"), ("bridge", "Bridge: DMX512 to WS2812"), ("audio", "Audio"), ("playground", "Playground")])
            + chapter("video", "Video", video) + chapter("bridge", "Bridge: DMX512 to WS2812", bridge)
            + chapter("audio", "Audio", audio) + chapter("playground", "Playground", play)
            + next_page("reference.html", "reference"))


# ---------------------------------------------------------------- write-up

def writeup_page(text, render, extra=None):
    """docs/writeup.md, whole, in document order. Its own '# ' heading becomes the subtitle under the page's one H1.
    Component markers (<!-- playground --> and so on) are filled in when present and ignored otherwise."""
    if "<!-- draw-summary -->" in text and "<!-- /draw-summary -->" in text:
        text = sync_summary(text)
    inline = lambda md: re.sub(r"^<p>|</p>$", "", render(md.strip()))
    m = re.match(r"\s*# (.+)\n", text)
    subtitle = inline(m[1]) if m else ""
    if m:
        text = text[m.end():]
    parts = re.split(r"^## (.+)$", text, flags=re.M)
    contents, sections = [], []
    if parts[0].strip():
        sections.append(f'<div class="writeup-intro body">{render(parts[0])}</div>')
    for heading, md in zip(parts[1::2], parts[2::2]):
        anchor = re.sub(r"[^a-z0-9]+", "-", heading.lower()).strip("-")
        contents.append((anchor, inline(heading)))
        sections.append(chapter(anchor, inline(heading), render(md)))
    markup = "".join(sections)
    components = {"playground": playground, "maple": maple, "draws": draw_results, **(extra or {})}
    for name, make in components.items():
        marker = f"<!-- {name} -->"
        if marker in markup:
            markup = markup.replace(marker, make(), 1)
    return (title("Write-up", subtitle) + (toc(contents) if len(contents) > 2 else "")
            + f'<article class="writeup">{markup}</article>' + next_page("verification.html", "verification"))
