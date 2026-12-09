"""Site pages in the Chronium layout: landing, Results, Verification, Demos and Write-up.

Headline numbers come from sitenums.py (one set for every page). Long prose comes from docs/writeup.md,
which is rendered whole on the Write-up page. Text written here is kept short.
"""
import json
from pathlib import Path
import re
from html import escape

from components import REPO, REV, draw_results, maple, maple_figure, playground, source
from sitenums import MEASUREMENT, N, run, t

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


def phone_flow(steps, cls=""):
    """A vertical, legible stand-in for a wide figure on phones: [(title, detail)] joined by arrows. Hidden on wide screens."""
    return (f'<ol class="phone-flow {cls}" aria-hidden="true">' + "".join(f'<li><b>{a}</b><span>{b}</span></li>' for a, b in steps) + '</ol>')


LADDER = [("Model", "the spec, in Python, from the manual"), ("RTL", "Verilog; matches the model every clock"),
          ("Gates", "synthesised netlist; 2,813 of 2,813 points equal"), ("Layout", "routed chip; 0 DRC, 0 LVS; timed tests pass"),
          ("Board", "Basys 3 FPGA; self-tests and timing pass"), ("Silicon", "not made yet")]
HOW_IT_RUNS = [("Host", "computer or microcontroller"), ("SPI, 4 pins", "loads the programs once"),
               ("Chronium", "engines 0, 1 and 2 each run their own program"), ("20 pins", "to the device or wire (UART, USB, ...)")]


def tiles(items):
    """A row of result tiles: (number, label, href)."""
    return '<div class="tiles">' + "".join(
        f'<a class="tile" href="{href}"><b>{num}</b><span>{label}</span></a>' for num, label, href in items) + '</div>'


def next_page(url, label):
    return f'<p class="next-page"><a href="{url}">Next: {escape(label)} <span aria-hidden="true">→</span></a></p>'


# ---------------------------------------------------------------- landing

def hero():
    return f'''<div class="hero"><div class="hero-text"><h1 class="pix">Chronium</h1>
<p class="desc">A protocol chip whose pin timing you can calculate.</p>
<p class="lede">Data can decide whether a pin changes, but not when. Three engines run short programs on counted clock ticks; every protocol is firmware. A whole-chip proof shows that, while the program’s branches and waits decide the same way, changing the data never moves an edge on any of the {t("pad-outputs")} protocol outputs.</p>
<p class="lede">Tiny Tapeout, IHP 130 nm, {t("tile")}, signed off at {t("signoff-clock")}.</p>
<p class="hero-actions"><a class="btn" href="writeup.html">Read the write-up</a>
<a href="playground/index.html">Open the playground</a> <a href="judges.html">For judges: ten minutes</a></p></div>
<figure class="screen media"><video data-autoloop data-frames="60" muted loop playsinline controls preload="auto" width="640" height="480"
poster="media/video/synthwave-poster.png" aria-label="Chip video: a car on a road toward a striped sun over a moving grid" src="media/video/synthwave.mp4"></video>
<figcaption class="cap">{t("hero-video", "A 60-frame preview of the VGA demo scene. The VGA demo also runs on a real monitor from the FPGA board.")}
<a href="demos.html#video">On the board</a></figcaption></figure></div>'''


def stats():
    return f'''<dl class="stats">
<div><dt>protocol output pins where data cannot move an edge, proven for runs of any length. <a href="verification.html#timing-proof">The proof</a></dt><dd>{t("pad-outputs-all", "15 of 15")}</dd></div>
<div><dt>of sigrok’s logic-level decoders ({t("blind-split")}): each transmitter written by a fresh AI agent and passed by sigrok on the chip’s reference model. {t("blind-access")} <a href="results.html">Results</a></dt><dd>{t("blind-strict")}</dd></div>
<div><dt>width of the measured input-to-output delay on the FPGA board: one clock, as predicted, with or without host traffic. <a href="verification.html#on-the-board">Board results</a></dt><dd>{t("reflex-band")}</dd></div></dl>'''


def timing_demo():
    return playground()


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


def protocol_row():
    """The protocols the brief asks for, as one row; the full table with programs and checks is in the write-up."""
    items = [("UART", ""), ("SPI controller", ""), ("SPI device", ""), ("I2C controller", ""), ("USB low speed", ""),
             ("USB full speed", "receive"), ("Ethernet 10BASE-T", ""), ("CAN 2.0A", "")]
    cells = "".join(f'<li>{name}' + (f' <small>{note}</small>' if note else '') + '</li>' for name, note in items)
    return (f'<section class="proto" id="protocols"><h2>The protocols the brief asks for</h2><ul class="proto-row">{cells}</ul>'
            '<p>All run in simulation; USB and Ethernet have not yet been tried with a real host or network. '
            '<a href="writeup.html#protocols">Programs and checks</a></p></section>')


def layout_render():
    return ('<figure class="home-render"><a href="tour.html"><img loading="lazy" src="media/render/pemu-v5-pixel-exploded-hero-1280.png" '
            'width="1280" height="720" style="image-rendering:pixelated" alt="Pixel-art view of the signed-off layout with its layers '
            'pulled apart: orange power straps and posts over blue, pink and purple signal wiring, with four pale SRAM blocks at the front"></a>'
            f'<figcaption>The signed-off layout ({t("tile")}, IHP 130 nm), drawn from the GDS. '
            '<a href="tour.html">Tour the layout</a></figcaption></figure>')


def short_limits():
    return f'''<ul class="limits"><li>No silicon. {t("fpga")}</li>
<li>The blind tests judged transmitters in simulation; the AI programmers could read the published decoder and judge source.</li>
<li>The timing proof covers digital RTL edges, not clock-to-pad delay or glitches on the routed chip.</li></ul>
<p><a href="verification.html#limits">All limits</a> · <a href="ai-usage.html">How AI was used</a></p>'''


# Old links into the former single long page. index.html sends these hashes to their new pages.
OLD_ANCHORS = {
    "evidence": "verification.html", "verification": "verification.html", "reproduce": "writeup.html#limits-and-reproduction",
    "limits-and-reproduction": "writeup.html#limits-and-reproduction", "the-timing-guarantee": "verification.html#timing-proof",
    "protocol-draw-results": "results.html", "maple-bus": "results.html#maple-bus",
    "hardware-and-area": "writeup.html#hardware-and-area", "serial-playground": "#timing",
}


def landing():
    redirects = ('<script>(function(){var m=' + json.dumps(OLD_ANCHORS) + ',h=location.hash.slice(1);'
                 'if(m[h])location.replace(m[h]);})();</script>')
    return (redirects + hero() + stats()
            + '<section class="home-timing" id="timing"><h2>Edge times follow from the program</h2>'
              '<p class="sub">Change byte B and compare the two traces.</p>' + timing_demo() + '</section>'
            + protocol_row() + layout_render()
            + '<section class="home-limits" id="limits"><h2>What is not shown</h2>' + short_limits() + '</section>'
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
         f"{t('chip-tests-pass')} tests pass, 1 optional test skipped. They run real firmware on the whole chip through the SPI pins against separately written device models.",
         "The device models are the project’s own.", run("test-run", "CI run")),
        ("Mutation testing", f"{t('mutants')} planted RTL bugs are caught by the tests.",
         "Bugs written by the same authors as the tests.", source("test/mutate.py", "Mutants")),
        ("Gates equal RTL", f"Sequential equivalence of the signed-off netlist and the RTL: {t('eq-points')} comparison points, none different.",
         "Delays. The SRAMs are black boxes.", run("eq-run", "CI run")),
        ("Gate-level simulation", f"The chip tests on the routed netlist: {t('gl-zero', '172 pass, 3 skipped')} with zero delay; "
         f"with SDF delays at {t('signoff-clock')}, {t('gl-timed-count')} pass at the slow, typical and fast corners.",
         "Three long bit-error-rate tests; the SRAM macros' internal timing beyond their own models.", run("gl-timed-run", "Timed run")),
        ("Blind protocols (sigrok)",
         f"{t('blind-strict')} of sigrok’s logic-level decoders ({t('blind-split')}) passed blind on the reference model; Round 3: {t('round3')}, "
         f"no rule broken. Draws 1 and 2 rerun through the SPI pins on the RTL: {t('draw-rtl-total')}.",
         "Receivers and real devices. The programmers could read the published decoder and judge source.", '<a href="results.html">Results</a>'),
        ("FPGA board (Basys 3)",
         f"Self-tests pass; VGA runs on a monitor; the reflex band is {t('reflex-band')} wide under every traffic case; "
         f"the bridge kept {t('bridge-board')} frames in a 120 ns band.",
         "Silicon. A 5 ns sampling probe, not a scope.", '<a href="#on-the-board">Below</a>'),
        ("Tests written from the specification",
         f"Another vendor’s AI wrote {t('outside-tests')} tests without seeing the code. The RTL passed {t('outside-pass')} "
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
<p>Checked by k-induction, so it holds for runs of any length; {t("pad-neg")} negative checks must each produce a counterexample. It does not cover wire and gate delays on the routed chip, inputs that change near a clock edge, the SPI MISO pin or the memories. {source("formal/ni_pad.v", "Matched inputs")} · {source("formal/ni_pad_sanity.sh", "Negative checks")} · <a href="isa.html#2-engines">Engine timing</a></p>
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
<li>{t("gl-timed", "Timed (SDF) gate-level simulation of the lock commit's layout passes 178 tests at the slow, typical and fast corners, but leaves out three long bit-error-rate tests; memory timing comes from the SRAM macros' own models.")} {run("gl-timed-run", "Timed gate-level run")}</li>
<li>The blind tests judged transmitters in simulation, and the AI programmers could read the published sigrok decoder and judge source. Receivers and real devices are not measured. {source("stranger/RECEIVE-PLAN.md", "Receive-test plan")}</li>
<li>Through SPI, one register write takes about {t("spi-write-clocks")} clocks, so programs that need data faster than that fail (FlexRay, LFAST). <a href="results.html#draws-on-the-chip">Analysis</a></li>
<li>The lockstep test is only as good as the model, which was written from the same specification.</li></ul>
<p><a href="writeup.html#limits-and-reproduction">Commands to reproduce every check</a> · {source("docs/verification.md", "Full verification records")}</p>'''


def on_the_board():
    from board import numbers
    b = numbers()
    w = lambda band: f'{band["width_ns"]:.1f} ± {band["width_sd_ns"]:.1f} ns'
    probe = rev_source("board-probe-rev", "docs/board-probe.md", "Probe method and wiring")
    fix = f'<a href="{REPO}/commit/{N["vga-fix-rev"]}">fix</a>'
    return f'''<p>The same chip RTL as the layout runs on a Basys 3 FPGA board at 50 MHz. {t("board-bringup", "The host reads the chip ID (0x5045) and the clock (50.000 MHz), and every on-chip self-test passes: UART loopback, record and replay (24 edges, every interval exact), USB loopback and Ethernet loopback.")} {run("fpga-run", "Bitstream build")}</p>
<p>Timing was measured with a XIAO RP2040 whose PIO samples the pins every 5 ns. It is a sampled edge timer, not a scope: it reports whole samples of a logic level, not voltages or rise times. {probe}</p>
<p><b>Reflex.</b> The latency theorem predicts a delay band exactly one clock (20 ns) wide whatever the host does; the board measured {t("reflex-none", w(b["none"]))} with no traffic and {t("reflex-hammer", w(b["hammer"]))} with the host hammering the chip, and 8 of 20,000 edges came one clock later during program-memory writes, the one case the theorem allows. <a href="writeup.html#measured-on-a-real-board">Charts and method</a></p>
<p><b>Bridge.</b> {t("bridge-board")} DMX frames reached the WS2812 output. The spread is {t("bridge-width", w(b["bridge"]))}, against 120 ns predicted. {t("bridge-offset", "5,000 of 5,000 frames inside the predicted window; the board adds a fixed ~12 ns pad delay, the same as in the reflex test.")} <a href="writeup.html#measured-on-a-real-board">Bridge chart</a></p>
<div class="tw"><table class="stack"><thead><tr><th>Test on the board</th><th>Result</th></tr></thead><tbody>
<tr><td data-label="Test">Bit-error test through the on-chip loopback, PRBS-7 and PRBS-15 at 142 kbit/s</td><td data-label="Result">{t("board-bert", "131 million bits, 0 errors")}</td></tr>
<tr><td data-label="Test">Timing X-ray: the UART receiver hit with glitches, compared with the prediction from its program</td><td data-label="Result">{t("board-xray", "0 of 20,153 cells differ")}</td></tr>
<tr><td data-label="Test">10 protocols captured on the probe and decoded by <code>sigrok-cli</code> (UART ×3, WS2812, CAN ×2, DMX and NEC replayed, 1-Wire and DALI push-pull copies)</td><td data-label="Result">{t("board-captures", "same decode as the stand-in; 1,615 of 1,616 edges within one sample of the model")} {run("board-capture-run", "sigrok run")}</td></tr>
<tr><td data-label="Test">Sound-card mode: a full song played from the board, recorded on the probe</td><td data-label="Result">{t("board-dac", "0.98 correlation with the stream sent")}</td></tr>
</tbody></table></div>
<p>{t("board-finding", "The board found three bugs, all in the host tool and all fixed, and no chip faults.")} <a href="{REPO}/commit/3da348f2">X-ray fix</a> · {fix.replace(">fix<", ">Exit fix<")} · <a href="{REPO}/tree/4777d9f1/docs/board-capture-2026-12-09">Captures</a></p>'''


def verification_page(render):
    hook = tiles([(t("pad-outputs-all", "15 of 15"), "protocol output pins covered by the pad-timing proof", "#timing-proof"),
                  (t("eq-points"), "netlist points equal to the RTL", "#evidence"),
                  (t("mutants"), "planted bugs caught", "#evidence"),
                  (t("reflex-band"), "measured input-to-output delay on the FPGA board: one clock, as predicted", "#on-the-board"),
                  (t("blind-strict"), "sigrok decoders passed blind on the model", "results.html")])
    hook += ('<figure class="hook"><img src="figures/wu-ladder.svg" width="800" height="200" alt="Six steps left to right: model, RTL, '
             'gates, layout, board, and silicon (not made yet), each checked against the one before">'
             '</figure>' + phone_flow(LADDER, "ladder"))
    hook += '<p class="judges-link"><a href="judges.html">For judges: five checks to run in ten minutes</a></p>'
    return doc("Verification", "How the chip was checked, what each check shows, and what it does not.", hook,
               [("evidence", "What each check shows"), ("timing-proof", "The pad-timing proof"),
                ("on-the-board", "On the FPGA board"), ("limits", "Limits")],
            chapter("evidence", "What each check shows", evidence_table())
            + chapter("timing-proof", "The pad-timing proof", timing_proof())
            + chapter("on-the-board", "On the FPGA board", on_the_board())
            + chapter("limits", "Limits", verification_limits()), next_page("results.html", "protocol results"))


# ---------------------------------------------------------------- results

def rev_source(rev_key, path, label):
    """A source link pinned to a branch commit that is not yet on the lock (marked in sitenums)."""
    return f'<a href="{REPO}/blob/{N[rev_key]}/{path}">{escape(label)}</a>'


def coverage_grid():
    """All 68 sigrok logic-level decoders by name, coloured by outcome, with the round that tested each.
    Names and rounds come from the write-up figure's data (docs/figures/wu-coverage-68.svg)."""
    svg = (Path(__file__).parent.parent / "figures/wu-coverage-68.svg").read_text()
    texts = re.findall(r"<text[^>]*>([^<]*)</text>", svg)[1:137]
    cells, counts = [], {"pass": 0, "out": 0, "none": 0}
    for name, rnd in zip(texts[::2], texts[1::2]):
        kind = {"raw only": "out", "not yet": "none"}.get(rnd, "pass")
        counts[kind] += 1
        label = {"raw only": "broke a rule", "not yet": "no pass yet"}.get(rnd, rnd)
        kind += " meas" if name in MEASUREMENT else ""
        cells.append(f'<li class="{kind}"><b>{escape(name).replace("_", "_<wbr>")}</b><span>{escape(label)}</span></li>')
    assert len(cells) == 68 and counts["pass"] == 60, counts
    legend = (f'<ul class="legend"><li><i class="sq"></i>Passed blind <b>{counts["pass"]}</b></li>'
              f'<li><i class="sq out"></i>Passed, but the attempt broke a rule <b>{counts["out"]}</b></li>'
              f'<li><i class="sq none"></i>No blind pass yet <b>{counts["none"]}</b></li>'
              f'<li><i class="sq meas-key"></i>Measurement decoder, counted apart from protocols</li></ul>')
    return (f'<figure class="coverage named"><ol class="decoders" aria-label="sigrok logic-level decoders and their outcome">{"".join(cells)}</ol>'
            f'{legend}<p class="tap-name" aria-hidden="true">Tap a square for its decoder.</p></figure>')


def results_page():
    tally = f'''<dl class="scoreline"><div><dt>of sigrok’s 68 logic-level decoders passed blind on the reference model: {t("blind-split")}</dt><dd>{t("blind-strict")}</dd></div>
<div><dt>in Round 3: the 18 protocols the project already ships plus Z80, written blind, no rule broken</dt><dd>{t("round3")}</dd></div></dl>'''
    rules = f'''<span id="how-the-draw-worked"></span><p>sigrok has 68 decoders that read logic signals directly. Each blind attempt gave one of them to a fresh AI programmer with the manual, examples, assembler and reference model, and no project history or human help. The programmer could also read the published sigrok decoder and judge source. The host could load firmware and supply data; the firmware had to do the protocol work (one pass, morse, used host help: the host looked up the dot-dash table). sigrok judged the pins of the reference model. {source("stranger/README.md", "Rules and transcripts")} · {source("stranger/SWEEP.md", "The catalogue")}</p>
<p>A decoder counts only if every judge passed it and the attempt broke no rule; repeats after harness faults are not counted.</p>
<div class="collapsibles"><details><summary>Count without the rule check, and what is missing</summary><p>Counting attempts that broke a rule, the total is {t("blind-raw")}. The most possible is 67: <code>ir_irmp</code> has no blind attempt. The other two without a blind pass are SWIM and RC-5, whose repeats came after harness faults and are not counted.</p></details></div>'''
    round3 = f'''<p>Round 3 gave the 18 protocols the project already ships, plus Z80, to fresh programmers in isolated sandboxes, with the project’s own programs for each protocol withheld. The rules and a prediction were published before any agent ran, and a public drand beacon (round {t("round3-drand")}) seeded the judge. Result: {t("round3")} pass every public judge, and no attempt broke a rule. {rev_source("round3-rev", "stranger/ROUND3-RESULTS.md", "Round 3 results")} · {run("round3-run", "sigrok run")}</p>
<p>{t("round4", "Round 4, the last eight decoders, is pre-registered and runs next.")}</p>'''
    fail = f'''<span id="verdicts"></span><span id="why-two-fail"></span><p>Draws 1 and 2 (20 decoders drawn at random) were also rerun on the chip’s RTL, with every host access sent over the SPI pins: {t("draw-rtl-total")} decode. FlexRay and LFAST pass on the reference model and fail on the chip for the same reason. Both refill the transmit FIFO from the host during the frame: FlexRay drains a 16-bit word every {t("flexray-clocks")} clocks and LFAST every 160. A write through the SPI port takes about {t("spi-write-clocks")} clocks, so the FIFO empties mid-frame. The limit is the host’s data rate through SPI, not the engine. {source("test/stranger_slowhost.py", "Host-rate experiment")} · {run("draw-run", "RTL workflow run")} · {source("stranger/README.md#grades", "Per-decoder grades")}</p>'''
    maple_text = '''<p>Maple uses two wires. Each takes a turn carrying a bit while the other signals when to read it. The frame ends with the exclusive-or (XOR) of its header and payload bytes. The chip has no XOR instruction. The programmer set the CRC polynomial to x⁸ + 1, so shifting the bytes through the checksum unit computes their XOR.</p>'''
    maple_after = f'''<p>The decoder recovered 24 of 24 payload bytes across six frames with no warnings. The functional gate-level trace matched the RTL for all {t("gl-clocks")} clocks. {source("stranger/results-rule8/test2/maple_bus.rtl.json", "RTL result")} · {source("stranger/maple_bus/NOTES.md", "Programmer’s notes")}</p>'''
    under = (f'<p class="grid-note">The 60 are {t("blind-split")}. {t("blind-new")} were new to the chip; {t("blind-shipped")} are protocols it already ships, '
             'rewritten blind in Round 3. All were judged on the reference model’s pins, not on the RTL or the board, and the '
             'programmers could read the published decoder and judge source.</p>')
    return doc("Protocol results", "A fresh AI agent wrote a transmitter for each sigrok decoder; sigrok judged it on the reference model. " + N["blind-access"], tally + coverage_grid() + under,
               [("how-it-works", "How the blind tests work"), ("round-3", "Round 3"),
                ("draws-on-the-chip", "Draws 1 and 2 on the chip"), ("maple-bus", "Worked example: Maple Bus")],
            chapter("how-it-works", "How the blind tests work", rules)
            + chapter("round-3", "Round 3", round3)
            + chapter("draws-on-the-chip", "Draws 1 and 2 on the chip", fail)
            + chapter("maple-bus", "Worked example: Maple Bus", maple_text + maple() + maple_after), next_page("demos.html", "demos"))


# ---------------------------------------------------------------- demos

def quadrant(anchor, name, line, visual, more, href):
    return (f'<article class="quad" id="{anchor}"><header><h2>{name}</h2><a class="more" href="{href}">{more}</a></header>'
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
    bridge = ('<img src="figures/board-bridge-quad.svg" width="760" height="430" alt="Histogram of 5,000 bridge latencies measured on '
              'the FPGA board, in a band 120 ns wide">')
    audio = ('<div class="listen-mini"><audio id="demo-band" controls preload="metadata" aria-label="Smooth Grooves" '
             'src="media/audio/smooth-grooves-band.mp3"></audio><div data-band="smooth-grooves" data-audio="demo-band" data-compact></div></div>')
    grid = ('<div class="quads">'
            + quadrant("video", "Video", f"640 × 480 VGA from three engines; it also runs on the FPGA board.",
                       video, "On the board", "#on-the-board")
            + quadrant("bridge", "Bridge", f"DMX512 in, WS2812 out. On the board: {t('bridge-board')} frames inside the predicted window.", bridge, "How it works", f"{REPO}/blob/{REV}/docs/bridge.md")
            + quadrant("audio", "Audio", "Three engines play a band on ten pins. Tap the roll to jump.", audio, "Full piano roll", "listen.html")
            + quadrant("maple", "Maple Bus", "Written blind from the manual; checksum from the CRC unit.",
                       maple_figure() + maple_packet(), "Worked example", "results.html#maple-bus")
            + '</div>')
    board = f'''<section class="board-row num" id="on-the-board" data-num="board-photos"><h2>On the FPGA board</h2><div class="board-media">
<div class="clip" style="flex:1.04"><video muted loop playsinline controls preload="metadata" width="720" height="694" poster="media/board/basys3-vga-clip-poster.jpg" aria-label="The chip's video on a Basys 3 FPGA board driving a monitor" src="media/board/basys3-vga-clip.mp4"></video></div>
<a style="flex:1.06" href="media/board/basys3-vga-text.jpg"><picture><source type="image/webp" sizes="(max-width: 700px) 100vw, 50vw" srcset="media/board/basys3-vga-text-640.webp 640w, media/board/basys3-vga-text.webp 1200w"><img src="media/board/basys3-vga-text.jpg" width="1200" height="1132" loading="lazy" decoding="async" alt="A monitor showing CHRONIUM, IHP 130NM, BASYS 3 in large text from the board"></picture></a></div>
<p class="board-cap">The chip’s video on a Basys 3 FPGA. After setup the board runs the scene on its own; the chip has no video hardware. {source("sw/programs/vga_sync.pasm", "vga_sync.pasm")} · <a href="verification.html#on-the-board">Board timing results</a></p></section>'''
    return ('<h1 class="sr-only">Demos: four programs on the same three engines</h1>'
            + '<div class="demos-head"><p class="phone-title">Demos</p><p>Four programs on the same three engines.</p></div>'
            + grid + board + next_page("reference.html", "reference"))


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
    # Long record tables (more than 10 rows) fold on the site; the full table is one click away and on GitHub.
    def fold(m):
        rows = m.group(0).count("<tr>") - 1
        return m.group(0) if rows <= 10 else (f'<details class="table-fold"><summary>All {rows} checks, with their records</summary>'
                                             f'{m.group(0)}</details>')
    markup = re.sub(r'<div class="tw"><table>.*?</table></div>', fold, markup, flags=re.S)
    # On the site, links to the site are relative, and the board charts are the same files as on Verification and Demos.
    markup = markup.replace("https://jeddfadhley.github.io/protocol-emulator-asic/", "")
    markup = markup.replace("figures/wu-board-reflex.svg", "figures/board-reflex.svg").replace("figures/wu-board-bridge.svg", "figures/board-bridge.svg")
    # Image paragraphs become figures; an italic paragraph right after an image is its caption.
    markup = re.sub(r'<p>\s*(<img [^>]*>)\s*</p>\s*<p>\s*<em>((?:(?!</p>).)*?)</em>((?:(?!</p>).)*)</p>',
                    r'<figure class="wu-fig">\1<figcaption>\2\3</figcaption></figure>', markup, flags=re.S)
    markup = re.sub(r'<p>\s*(<img [^>]*>)\s*</p>', r'<figure class="wu-fig">\1</figure>', markup)
    # Detailed timing drawings keep their size on phones and scroll sideways, with a visible cue.
    markup = re.sub(r'<figure class="wu-fig">(<img [^>]*(?:wu-tick-ruler|wu-proof)[^>]*>)',
                    r'<figure class="wu-fig scroll-phone"><p class="scroll-cue">Scroll sideways to see the whole drawing →</p><div class="scroller">\1</div>', markup)
    # The first figure is the page's opening visual, shown under the title instead of inside the first section.
    first = re.search(r'<figure class="wu-fig">.*?</figure>', markup, flags=re.S)
    hook = ""
    if first:
        hook = first.group(0).replace('class="wu-fig"', 'class="hook"', 1)
        if "wu-how-it-runs" in hook:
            hook = hook.replace("<figcaption>", phone_flow(HOW_IT_RUNS) + "<figcaption>", 1)
        markup = markup[:first.start()] + markup[first.end():]
        # The layout loop: the markdown shows its poster; the site plays the loop (paused under reduced motion).
        loop = re.search(r'<img alt="([^"]*)" src="(media/render/pemu-v5-pixel-loop-(\d+))-poster\.png"\s*/?>', hook)
        if loop:
            alt, stem, width = loop.groups()
            hook = hook.replace('class="hook"', 'class="hook media loop"', 1).replace(loop.group(0),
                f'<video data-autoloop muted loop playsinline controls preload="metadata" width="{width}" height="{int(width) * 9 // 16}" '
                f'poster="{stem}-poster.png" aria-label="{alt}"><source src="{stem}.webm" type="video/webm">'
                f'<source src="{stem}.mp4" type="video/mp4"></video>', 1)
    lead = (subtitle or "How the chip works and how it was checked.") + ' <a href="writeup.pdf">PDF</a>'
    return doc("Write-up", lead, hook, contents,
               f'<article class="writeup">{markup}</article>', next_page("verification.html", "verification"))


# ---------------------------------------------------------------- judges

def judges_page(render):
    """docs/judges.md on one screen: the claim as the lead, the five checks as one table (cards on phones), the limits.
    Template keys are not allowed in judges.md (tools/selfcheck.py)."""
    text = re.sub(r"<!--.*?-->", "", (Path(__file__).parent.parent / "judges.md").read_text(), flags=re.S)
    head, rest = text.split("\n## Five checks\n", 1)
    checks, limits = rest.split("\n## Limits\n", 1)
    claim = re.search(r"\*\*(.+?)\*\*", head, re.S).group(1)
    body = (render(checks).replace("https://jeddfadhley.github.io/protocol-emulator-asic/", "")
            .replace(f"{REPO}/blob/{REV}/docs/verification.md", "verification.html"))
    heads = re.findall(r"<th>(.*?)</th>", body)
    def label(row):
        cells = re.findall(r"<td>(.*?)</td>", row.group(0), re.S)
        return "<tr>" + labelled(cells, heads) + "</tr>"
    body = re.sub(r"<tr>\s*<td>.*?</tr>", label, body, flags=re.S).replace("<table>", '<table class="stack checks">', 1)
    return doc("For judges: ten minutes", escape(claim), "", [],
               f'<section class="judges" id="checks"><h2>Five checks</h2>{body}</section>'
               f'<section class="judges" id="limits"><h2>Limits</h2>{render(limits)}</section>')
