"""Site pages in the Chronium layout: landing, Results, Verification, Demos and Write-up.

Headline numbers come from sitenums.py (one set for every page). Long prose comes from docs/writeup.md,
which is rendered whole on the Write-up page. Text written here is kept short.
"""
import json
from pathlib import Path
import re
from html import escape

from components import REPO, draw_results, maple, maple_figure, playground, source
from sitenums import N, run, t

bridge_source = source  # the bridge is on the lock commit


def labelled(cells, headers):
    """Table cells with data-label, so narrow screens can show each row as a card."""
    return "".join(f'<td data-label="{h}">{c}</td>' for c, h in zip(cells, headers))


def chapter(anchor, heading, body, sub="", label=""):
    return (f'<section class="chapter" id="{anchor}">' + (f'<p class="label">{label}</p>' if label else '')
            + f'<h2>{heading}</h2>' + (f'<p class="sub">{sub}</p>' if sub else '') + f'<div class="body">{body}</div></section>')


def title(heading, intro=""):
    return f'<header class="extra-title"><h1>{heading}</h1>' + (f'<p class="intro">{intro}</p>' if intro else '') + '</header>'


def toc(items):
    """Contents list: a slim sticky side column on wide screens, a collapsed list on phones."""
    links = "".join(f'<li><a href="#{a}">{h}</a></li>' for a, h in items)
    return links


def doc(heading, lead, hook, contents, body, after=""):
    """Inner page: title, one plain sentence and a visual first; contents beside the text, never first."""
    links = toc(contents)
    side = f'<aside class="side"><nav aria-label="On this page"><p>On this page</p><ol>{links}</ol></nav></aside>' if contents else ""
    fold = (f'<details class="toc-fold"><summary>On this page</summary><ol>{links}</ol></details>') if contents else ""
    return (f'<div class="doc">{side}<div class="doc-main"><header class="doc-head"><h1>{heading}</h1>'
            f'<p class="lead">{lead}</p></header>{hook}{fold}{body}{after}</div></div>')


def tiles(items):
    """A row of result tiles: (number, label, href)."""
    return '<div class="tiles">' + "".join(
        f'<a class="tile" href="{href}"><b>{num}</b><span>{label}</span></a>' for num, label, href in items) + '</div>'


def next_page(url, label):
    return f'<p class="next-page"><a href="{url}">Next: {escape(label)} <span aria-hidden="true">→</span></a></p>'


# ---------------------------------------------------------------- landing

def hero():
    return f'''<div class="hero"><div class="hero-text"><h1 class="pix">Chronium</h1>
<p class="desc">A programmable protocol chip in which data can decide whether a pin changes, but not when.</p>
<p class="lede">Three engines run short programs on counted clock ticks; every protocol is firmware. A whole-chip proof shows that changing the data never moves an edge on any of the {t("pad-outputs")} protocol outputs.</p>
<p class="lede">Tiny Tapeout, IHP 130 nm, {t("tile")}, signed off at {t("signoff-clock")}. No silicon yet; {t("fpga-short", "it runs on a Basys 3 FPGA board")}.</p>
<p class="hero-actions"><a class="btn" href="writeup.html">Read the write-up</a>
<a href="playground/index.html">Open the playground</a></p></div>
<figure class="screen media"><video data-autoloop data-frames="60" muted loop playsinline controls preload="auto" width="640" height="480"
poster="media/video/synthwave-poster.png" aria-label="Chip video: a car on a road toward a striped sun over a moving grid" src="media/video/synthwave.mp4"></video>
<figcaption class="cap">{t("hero-video", "The chip’s VGA output, recorded from the browser model (60 frames, engines 0, 1 and 2). The same programs drive a real monitor from the FPGA board.")}
<a href="demos.html#video">On the board</a></figcaption></figure></div>'''


def stats():
    return f'''<dl class="stats">
<div><dt>protocol outputs where data cannot move an edge, proven for runs of any length. <a href="verification.html#timing-proof">The proof</a></dt><dd>{t("pad-outputs")}</dd></div>
<div><dt>of sigrok’s logic-level decoders passed blind (strict). <a href="results.html">Results</a></dt><dd>{t("blind-strict")}</dd></div>
<div><dt>reflex band measured on the FPGA board, one clock as predicted, with or without host traffic. <a href="verification.html#on-the-board">Board results</a></dt><dd>{t("reflex-band")}</dd></div></dl>'''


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


def demo_cards(local=False):
    base = "" if local else "demos.html"
    cards = [
        (f"{base}#video", '<img class="pixel" width="640" height="480" src="media/video/synthwave-poster.png" alt="">', "Video",
         t("demo-video", "640 × 480 VGA from three engines, on a real monitor from the FPGA board.")),
        (f"{base}#bridge", '<img src="figures/v5-bridge-thumb.svg" width="400" height="150" alt="">', "Bridge",
         f"DMX512 in, WS2812 out, latency predicted from tick counts: {t('bridge-window')}."),
        (f"{base}#audio", '<img src="figures/v5-band-thumb.svg" width="400" height="150" alt="">', "Audio",
         "Three engines play a band on ten pins."),
        ("results.html#maple-bus", maple_figure(), "Maple Bus",
         "A protocol it was not designed for, written blind from the manual."),
    ]
    return ('<div class="cards4">' + "".join(
        f'<article class="demo"><a class="thumb" href="{href}" tabindex="-1" aria-hidden="true">{img}</a>'
        f'<h3><a href="{href}">{name}</a></h3><p>{line}</p></article>' for href, img, name, line in cards) + '</div>')


def short_limits():
    return f'''<ul class="limits"><li>No silicon. {t("fpga")}</li>
<li>The blind tests judged transmitters in simulation; the AI programmers could read the published decoder source.</li>
<li>The timing proof covers digital RTL edges, not clock-to-pad delay or glitches on the routed chip.</li></ul>
<p><a href="verification.html#limits">All limits</a> · <a href="ai-usage.html">How AI was used</a></p>'''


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
        ("Gate-level simulation", f"The chip tests on the routed netlist: {t('gl-zero', '172 pass, 3 skipped')} with zero delay; "
         f"with SDF delays at {t('signoff-clock')}, {t('gl-timed-count', '169 of 169')} pass at the slow, typical and fast corners.",
         "Three long bit-error-rate tests; the SRAM macros' internal timing beyond their own models.", run("gl-timed-run", "Timed run")),
        ("Blind protocols (sigrok)",
         f"{t('blind-strict')} of sigrok’s logic-level decoders passed blind (strict); Round 3: {t('round3')}, "
         f"{t('round3-breaches')} breaches. Draws 1 and 2 rerun through the SPI pins on the RTL: {t('draw-rtl-total')}.",
         "Receivers and real devices. The programmers could read the decoder source.", '<a href="results.html">Results</a>'),
        ("FPGA board (Basys 3)",
         f"Self-tests pass; VGA runs on a monitor; the reflex band is {t('reflex-band')} wide under every traffic case; "
         f"the bridge kept {t('bridge-board')} frames in a 120 ns band.",
         "Silicon. A 5 ns sampling probe, not a scope.", '<a href="#on-the-board">Below</a>'),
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
    return f'''<ul class="limits"><li>No silicon. {t("fpga")} {run("fpga-run", "Bitstream build")}</li>
<li>{t("gl-timed", "Timed (SDF) gate-level simulation of the signed-off layout passes 169 tests at the slow, typical and fast corners, but leaves out three long bit-error-rate tests; memory timing comes from the SRAM macros' own models.")} {run("gl-timed-run", "Timed gate-level run")}</li>
<li>The blind tests judged transmitters in simulation, and the AI programmers could read the published sigrok decoder source. Receivers and real devices are not measured. {source("stranger/RECEIVE-PLAN.md", "Receive-test plan")}</li>
<li>Through SPI, one register write takes about {t("spi-write-clocks")} clocks, so programs that need data faster than that fail (FlexRay, LFAST). <a href="results.html#draws-on-the-chip">Analysis</a></li>
<li>The lockstep test is only as good as the model, which was written from the same specification.</li></ul>'''


def on_the_board():
    from board import numbers
    b = numbers()
    w = lambda band: f'{band["width_ns"]:.1f} ± {band["width_sd_ns"]:.1f} ns'
    probe = rev_source("board-probe-rev", "docs/board-probe.md", "Probe method and wiring")
    fix = f'<a href="{REPO}/commit/{N["vga-fix-rev"]}">fix</a>'
    return f'''<p>The same chip RTL as the layout runs on a Basys 3 FPGA board at 50 MHz. {t("board-bringup", "The host reads the chip ID (0x5045) and the clock (50.000 MHz), and every on-chip self-test passes: UART loopback, record and replay (24 edges, every interval exact), USB loopback and Ethernet loopback.")} {run("fpga-run", "Bitstream build")}</p>
<p>Timing was measured with a XIAO RP2040 whose PIO samples the pins every 5 ns. It is a sampled edge timer, not a scope: it reports whole samples of a logic level, not voltages or rise times. {probe}</p>
<h3>Reflex latency</h3>
<p>The latency theorem says OUT rises exactly 3 clocks after the clock edge that samples IN low. For an input that changes between clock edges, the measured delay should fill a band one clock (20 ns) wide, whatever the host does. Measured widths: {t("reflex-none", w(b["none"]))} with no traffic, {t("reflex-hammer", w(b["hammer"]))} with the host hammering the chip, and {t("reflex-imem", w(b["imem"]))} during instruction-memory writes. In that last case 8 of 20,000 edges came exactly one clock later, as the theorem allows for each write to that engine’s program memory. The band sits {t("board-pad")} later than the theorem’s 60 to 80 ns: a fixed board and pad delay.</p>
<figure class="card"><a href="figures/board-reflex.svg"><img src="figures/board-reflex.svg" width="760" height="410" alt="Histograms of the reflex delay for three traffic cases, each filling the same 20 ns band; eight IMEM-write edges sit one clock later"></a></figure>
<h3>Bridge latency</h3>
<p>{t("bridge-board")} DMX frames reached the WS2812 output. The spread is {t("bridge-width", w(b["bridge"]))}, against 120 ns predicted. {t("bridge-offset", "5,000 of 5,000 frames inside the predicted window; the board adds a fixed ~12 ns pad delay, the same as in the reflex test.")}</p>
<figure class="card"><a href="figures/board-bridge.svg"><img src="figures/board-bridge.svg" width="760" height="250" alt="Histogram of 5,000 bridge latencies, all inside the dashed predicted 120 ns window"></a></figure>
<h3>What the board found</h3>
<p>{t("board-finding", "Running the VGA scene on the board exposed a host-tool bug: posted writes still queued when the tool exited were dropped, so the last setup words never reached the chip. The tool now waits for them.")} {fix}</p>'''


def verification_page(render):
    hook = tiles([(t("pad-outputs"), "outputs covered by the pad-timing proof", "#timing-proof"),
                  (t("eq-points"), "netlist points equal to the RTL", "#evidence"),
                  (t("mutants"), "planted bugs caught", "#evidence"),
                  (t("reflex-band"), "reflex band on the FPGA board, as predicted", "#on-the-board"),
                  (t("blind-strict"), "sigrok decoders passed blind", "results.html")])
    return doc("Verification", "How the chip was checked, what each check shows, and what it does not.", hook,
               [("evidence", "What each check shows"), ("timing-proof", "The pad-timing proof"),
                ("on-the-board", "On the FPGA board"), ("reproduce", "Reproduce"), ("limits", "Limits")],
            chapter("evidence", "What each check shows", evidence_table())
            + chapter("timing-proof", "The pad-timing proof", timing_proof())
            + chapter("on-the-board", "On the FPGA board", on_the_board())
            + chapter("reproduce", "Reproduce", render("From the repository root, with the toolchain installed "
                      "or in the dev container:\n\n" + REPRODUCE)
                      + '<p>' + source("docs/verification.md", "Full verification records") + '</p>')
            + chapter("limits", "Limits", verification_limits()), next_page("results.html", "blind protocol results"))


# ---------------------------------------------------------------- results

def rev_source(rev_key, path, label):
    """A source link pinned to a branch commit that is not yet on the lock (marked in sitenums)."""
    return f'<a href="{REPO}/blob/{N[rev_key]}/{path}">{escape(label)}</a>'


def coverage_grid():
    """68 squares, one per sigrok logic-level decoder, coloured by the test that passed it blind (strict)."""
    groups = [("Draw 1", 9, "var(--s3)"), ("Draw 2", 10, "var(--s2)"), ("Catalogue sweep", 22, "var(--s1)"),
              ("Round 3", 19, "var(--pass)"), ("Raw only (sweep breaches)", 5, "outline"), ("No blind pass", 3, "empty")]
    cells, legend = [], []
    for name, n, colour in groups:
        cls = {"outline": "sq out", "empty": "sq none"}.get(colour, "sq")
        style = "" if colour in ("outline", "empty") else f' style="background:{colour}"'
        cells += [f'<i class="{cls}"{style}></i>'] * n
        legend.append(f'<li><i class="{cls}"{style}></i>{name} <b>{n}</b></li>')
    return (f'<figure class="coverage" role="img" aria-label="68 squares: 60 decoders passed blind (strict), 5 more raw, 3 without a blind pass">'
            f'<div class="squares" aria-hidden="true">{"".join(cells)}</div><ul class="legend" aria-hidden="true">{"".join(legend)}</ul></figure>')


def results_page():
    tally = f'''<dl class="scoreline"><div><dt>of sigrok’s 68 logic-level decoders passed blind (strict)</dt><dd>{t("blind-strict")}</dd></div>
<div><dt>Round 3 decoders passing every public judge, {t("round3-breaches")} breaches</dt><dd>{t("round3")}</dd></div></dl>'''
    rules = f'''<span id="how-the-draw-worked"></span><p>sigrok has 68 decoders that read logic signals directly. Each blind attempt gave one of them to a fresh AI programmer with the manual, examples, assembler and reference model, and no project history or human help. The programmer could also read the published sigrok decoder source. The host could load firmware and supply data; the firmware had to do the protocol work. sigrok judged the pins of the reference model. {source("stranger/README.md", "Rules and transcripts")} · {source("stranger/SWEEP.md", "The catalogue")}</p>
<p>“Strict” counts a decoder only if every judge passed it and the attempt broke no rule; repeats after harness faults are not counted.</p>
<div class="collapsibles"><details><summary>Raw count and what is missing</summary><p>Without the breach rule the count is {t("blind-raw")}. The most possible is 67: <code>ir_irmp</code> has no blind attempt. The other two without a blind pass are SWIM and RC-5, whose repeats came after harness faults and are not counted.</p></details></div>'''
    round3 = f'''<p>Round 3 gave the 18 protocols the project already ships, plus Z80, to fresh programmers in isolated sandboxes, with the project’s own programs for each protocol withheld. The rules and a prediction were published before any agent ran, and a public drand beacon (round {t("round3-drand")}) seeded the judge. Result: {t("round3")} pass every public judge, with {t("round3-breaches")} breaches. {rev_source("round3-rev", "stranger/ROUND3-RESULTS.md", "Round 3 results")} · {run("round3-run", "sigrok run")}</p>
<p>{t("round4", "Round 4, the last eight decoders, is pre-registered and runs next.")}</p>'''
    fail = f'''<span id="verdicts"></span><span id="why-two-fail"></span><p>Draws 1 and 2 were also rerun on the chip’s RTL, with every host access sent over the SPI pins: {t("draw-rtl-total")} decode. FlexRay and LFAST pass on the reference model and fail on the chip for the same reason. Both refill the transmit FIFO from the host during the frame: FlexRay drains a 16-bit word every {t("flexray-clocks")} clocks and LFAST every 160. A write through the SPI port takes about {t("spi-write-clocks")} clocks, so the FIFO empties mid-frame. The limit is the host’s data rate through SPI, not the engine. {source("test/stranger_slowhost.py", "Host-rate experiment")} · {run("draw-run", "RTL workflow run")}</p>'''
    maple_text = '''<p>Maple uses two wires. Each takes a turn carrying a bit while the other signals when to read it. The frame ends with the exclusive-or (XOR) of its header and payload bytes. The chip has no XOR instruction. The programmer set the CRC polynomial to x⁸ + 1, so shifting the bytes through the checksum unit computes their XOR.</p>'''
    maple_after = f'''<p>The decoder recovered 24 of 24 payload bytes across six frames with no warnings. The functional gate-level trace matched the RTL for all {t("gl-clocks")} clocks. {source("stranger/results-rule8/test2/maple_bus.rtl.json", "RTL result")} · {source("stranger/maple_bus/NOTES.md", "Programmer’s notes")}</p>'''
    return doc("Blind protocol results", "Fresh AI programmers wrote protocols the chip was not designed for, from the "
               "manual alone, and sigrok judged them.", coverage_grid() + tally,
               [("how-it-works", "How the blind tests work"), ("round-3", "Round 3"),
                ("draws-on-the-chip", "Draws 1 and 2 on the chip"), ("maple-bus", "Worked example: Maple Bus")],
            chapter("how-it-works", "How the blind tests work", rules)
            + chapter("round-3", "Round 3", round3)
            + chapter("draws-on-the-chip", "Draws 1 and 2 on the chip", fail + draw_results())
            + chapter("maple-bus", "Worked example: Maple Bus", maple_text + maple() + maple_after), next_page("demos.html", "demos"))


# ---------------------------------------------------------------- demos

def quadrant(anchor, name, line, visual, more):
    return (f'<article class="quad" id="{anchor}-demo"><header><h2>{name}</h2><a class="more" href="#{anchor}">{more}</a></header>'
            f'<p>{line}</p><div class="vis">{visual}</div></article>')


def maple_packet():
    """The decoded frame under the checksum trace: every byte, and the checksum as the XOR of the others."""
    frame = json.loads((Path(__file__).parent / "maple-frame.json").read_text())
    cells = "".join(f'<li class="{f["field"]}"><b>{f["byte"]}</b><span>{f["field"]}</span></li>' for f in frame["fields"])
    return f'<ol class="packet" aria-label="Decoded Maple Bus frame">{cells}</ol><p class="packet-note">Checksum EF = XOR of the eight bytes before it, as sigrok decoded it.</p>'


def demos_page():
    """One screen: four live demos in a 2 x 2 grid. Details follow below the fold."""
    video = ('<video class="fill" data-autoloop data-frames="60" muted loop playsinline preload="auto" width="640" height="480" '
             'poster="media/video/title-poster.png" aria-label="Chip video: CHRONIUM over a striped sun, palms either side of a road, a car" '
             'src="media/video/title.mp4"></video>')
    bridge = ('<img src="figures/board-bridge-quad.svg" width="760" height="290" alt="Histogram of 5,000 bridge latencies measured on '
              'the FPGA board, in a band 120 ns wide">')
    audio = ('<div class="listen-mini"><audio id="demo-band" controls preload="metadata" aria-label="Smooth Grooves" '
             'src="media/audio/smooth-grooves-band.mp3"></audio><div data-band="smooth-grooves" data-audio="demo-band" data-compact></div></div>')
    grid = ('<div class="quads">'
            + quadrant("video", "Video", f"640 × 480 VGA from three engines; it also runs on the FPGA board.",
                       video, "Board clip")
            + quadrant("bridge", "Bridge", f"DMX512 in, WS2812 out. On the board: {t('bridge-board')} frames inside the predicted window.", bridge, "Details")
            + quadrant("audio", "Audio", "Three engines play a band on ten pins. Tap the roll to jump.", audio, "Piano roll")
            + quadrant("maple", "Maple Bus", "Written blind from the manual; checksum from the CRC unit.",
                       maple_figure() + maple_packet(), "Program")
            + '</div>')
    video_more = f'''<div class="todo-lock board-media" data-todo="board-photos"><figure class="media"><video muted loop playsinline controls preload="metadata" width="720" height="694"
poster="media/board/basys3-vga-clip-poster.jpg" aria-label="The chip's video on a Basys 3 FPGA board driving a monitor" src="media/board/basys3-vga-clip.mp4"></video>
<figcaption>The chip’s video on a Basys 3 FPGA. After setup the board runs the scene on its own.</figcaption></figure>
<div class="grid2"><figure><a href="media/board/basys3-vga-scene.jpg"><img src="media/board/basys3-vga-scene.jpg" width="1200" height="1102" loading="lazy" alt="A monitor showing the sun, palms, road and car, driven by the Basys 3 board in front of it"></a></figure>
<figure><a href="media/board/basys3-vga-text.jpg"><img src="media/board/basys3-vga-text.jpg" width="1200" height="1132" loading="lazy" alt="A monitor showing CHRONIUM, IHP 130NM, BASYS 3 in large text from the board"></a></figure></div></div>
<p>{t("demo-video-long", "Engine 0 makes the sync pulses, engine 1 draws the sky, sun, palms and road from packet RAM, and engine 2 draws the car.")} The chip has no video hardware. {source("sw/programs/vga_sync.pasm", "vga_sync.pasm")} · <a href="playground/index.html#vga">VGA example in the playground</a></p>'''
    bridge_more = f'''<p>Engine 0 receives DMX512 at full clock speed; engine 1 drives the LED strip. The kept channels pass through the packet RAM and the host does nothing after setup. The latency window, {t("bridge-window")} ({t("bridge-us")} at {t("run-clock")}), was calculated from tick counts before it was measured. On the board: 5,000 of 5,000 frames inside the predicted window; the board adds a fixed ~12 ns pad delay, the same as in the reflex test. <a href="verification.html#on-the-board">Board method and charts</a></p>
<p>{bridge_source("docs/bridge.md", "How it works")} · {bridge_source("sw/programs/dmx_bridge_rx.pasm", "dmx_bridge_rx.pasm")} · {bridge_source("sw/programs/ws2812_bridge.pasm", "ws2812_bridge.pasm")}</p>'''
    audio_more = f'''<p>Chords on engine 0; melody, bass and counter-melody on engine 1; drums on engine 2, whose noise comes from its CRC unit. Rendered from the reference model’s pins. <a href="listen.html">Full piano roll and pin scope</a> · {source("docs/band.md", "Arrangement")}</p>'''
    maple_more = '''<p>The full program, the decoded frame and the gate-level result are on the results page. <a href="results.html#maple-bus">Maple Bus worked example</a></p>'''
    return ('<h1 class="sr-only">Demos: four programs on the same three engines, each firmware only</h1>'
            + '<p class="swipe-hint">Swipe sideways for all four demos.</p>' + grid
            + '<div class="demo-details">'
            + chapter("video", "Video on the board", video_more) + chapter("bridge", "Bridge: DMX512 to WS2812", bridge_more)
            + chapter("audio", "Audio", audio_more) + chapter("maple", "Maple Bus", maple_more) + '</div>'
            + next_page("reference.html", "reference"))


# ---------------------------------------------------------------- write-up

def writeup_page(text, render, extra=None):
    """docs/writeup.md, whole, in document order. Its own '# ' heading becomes the subtitle under the page's one H1.
    Component markers (<!-- playground --> and so on) are filled in when present and ignored otherwise."""
    # The write-up's own draw summary is kept as written. Internal comments (LOCK notes) never reach the page;
    # only the component markers survive until they are replaced below.
    text = re.sub(r"<!--(?!\s*(?:playground|maple|draws|area)\s*-->).*?-->", "", text, flags=re.S)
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
    # Image paragraphs become figures; an italic paragraph right after an image is its caption.
    markup = re.sub(r'<p>\s*(<img [^>]*>)\s*</p>\s*<p>\s*<em>((?:(?!</p>).)*?)</em>((?:(?!</p>).)*)</p>',
                    r'<figure class="wu-fig">\1<figcaption>\2\3</figcaption></figure>', markup, flags=re.S)
    markup = re.sub(r'<p>\s*(<img [^>]*>)\s*</p>', r'<figure class="wu-fig">\1</figure>', markup)
    # The first figure is the page's opening visual, shown under the title instead of inside the first section.
    first = re.search(r'<figure class="wu-fig">.*?</figure>', markup, flags=re.S)
    hook = ""
    if first:
        hook = first.group(0).replace('class="wu-fig"', 'class="hook"', 1)
        markup = markup[:first.start()] + markup[first.end():]
    return doc("Write-up", subtitle or "How the chip works and how it was checked.", hook, contents,
               f'<article class="writeup">{markup}</article>', next_page("verification.html", "verification"))
