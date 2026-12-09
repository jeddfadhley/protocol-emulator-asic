"""Site pages in the Chronium layout: landing, Results, Verification, Demos and Write-up.

Headline numbers come from sitenums.py (one set for every page). Long prose comes from docs/writeup.md,
which is rendered whole on the Write-up page. Text written here is kept short.
"""
import json
from pathlib import Path
import re
from html import escape

from components import REPO, REV, draw_results, maple, maple_figure, playground, source
from scrolly import K, scrolly, section
from sitenums import LIMITS, MEASUREMENT, N, STORY_SENTENCE, STORY_SHORT, run, t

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
          ("Gates", "synthesised netlist; 2,813 of 2,813 points equal"), ("Layout", "routed chip; read back from the GDS and proved equal to the RTL"),
          ("Board", "Basys 3 FPGA; self-tests and timing pass")]
HOW_IT_RUNS = [("Host", "computer or microcontroller"), ("SPI, 4 pins", "loads the programs once"),
               ("Chronium", "engines 0, 1 and 2 each run their own program"), ("20 pins", "to the device or wire (UART, USB, ...)")]


def stat(big, say):
    """The site's one stat block: a big number or statement in the pixel font, its explanation in the sans under it."""
    return f'<div class="stat"><p class="big">{big}</p><p class="say">{say}</p></div>'


def next_page(url, label):
    return f'<p class="next-page"><a href="{url}">Next: {escape(label)} <span aria-hidden="true">→</span></a></p>'


# ---------------------------------------------------------------- landing

def hero():
    return f'''<div class="hero"><div class="hero-text"><h1 class="pix">Chronium</h1>
<p class="desc">{escape(STORY_SHORT)}</p>
<p class="lede">{escape(STORY_SENTENCE)} Three engines run short programs on counted clock ticks, and a whole-chip proof covers all {t("pad-outputs")} protocol outputs.</p>
<p class="lede">Tiny Tapeout, IHP 130 nm, {t("tile")}, signed off at {t("signoff-clock")}.</p>
<p class="hero-actions"><a class="btn" href="writeup.html">Read the write-up</a>
<a href="playground/index.html">Open the playground</a> <a href="writeup.html#check-it-yourself">Check it yourself: five commands</a></p></div>
{hero_spin()}</div>'''


SPIN = "media/render/pemu-v5-pixel-spin-960"


def hero_spin():
    """The signed-off layout turning once every 12 s. The poster is the first-screen image; report.js adds the
    video (WebM, else MP4) unless the reader asked for reduced motion, and makes the picture a pause button."""
    return (f'<figure class="hero-spin"><div class="spin" data-spin="{SPIN}">'
            f'<picture><source type="image/webp" srcset="{SPIN}-poster.webp">'
            f'<img src="{SPIN}-poster.png" width="960" height="720" fetchpriority="high" decoding="async" '
            'alt="Pixel-art view of the signed-off layout, layers slightly pulled apart: orange power straps over pink, '
            'blue and purple wiring, four pale SRAM blocks, on a magenta grid"></picture></div>'
            f'<figcaption>The signed-off layout ({t("tile")}, IHP 130 nm), drawn from its GDS. '
            '<br><a class="tour-btn" href="tour.html">Take the layout tour</a></figcaption></figure>')


def stats():
    return ('<div class="stats">'
            + stat(f'{t("pad-outputs-all", "15 of 15")}',
                   f'protocol output pins where data cannot move an edge, proven for runs of any length, for programs whose branches and waits decide the same way. Of the {t("timing-configs")} shipped program configurations, {t("timing-fixed")} that write pins meet that condition, {t("timing-flagged")} are flagged by the checker and {t("timing-nowrite")} write no pin. <a href="verification.html#timing-proof">The proof</a>')
            + stat(f'{t("blind-strict")}',
                   f'of sigrok’s 68 logic-level decoders passed: every transmitter written blind by a fresh AI agent and judged by sigrok’s own decoder on the reference model ({t("blind-split")}). Not a hidden test: the agents could read the decoder source. <a href="results.html">Results</a>')
            + stat(f'{t("reflex-band")}',
                   f'width of the measured input-to-output delay on the FPGA board, sampled every 5 ns and fitted over thousands of edges: one clock, as predicted, with or without host traffic. 8 of 20,000 edges with the host writing program memory land exactly one clock late, the one case the proof allows. <a href="writeup.html#measured-on-a-real-board">Board results</a>')
            + '</div>')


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
     [("sw/programs/eth_tx_fcs.pasm", "Program"), ("sw/tests/test_eth.py", "Tests"), ("docs/ethernet.md", "Notes")]),
    ("CAN 2.0A", "<code>can_tx</code> 21, <code>can_rx_line</code> 42", "sigrok decoder; the receiver acknowledges valid frames",
     "Done in simulation", [("sw/programs/can_rx_line.pasm", "Program"), SIGROK]),
]


def protocol_row():
    """The protocols the brief asks for, in one line; programs and checks are in the write-up."""
    return ('<section class="proto" id="protocols"><p>UART, SPI, I2C, USB, Ethernet and CAN are programs of 4 to 42 instructions '
            '(the USB device is larger); all run in simulation. <a href="writeup.html#protocols">Programs and checks</a></p></section>')


def limits_list():
    """The canonical four limits (sitenums.LIMITS), the same words on every page."""
    return '<ul class="limits">' + "".join(f"<li>{escape(l)}</li>" for l in LIMITS) + '</ul>'


# Old links into the former single long page. index.html sends these hashes to their new pages.
OLD_ANCHORS = {
    "evidence": "verification.html", "verification": "verification.html", "reproduce": "writeup.html#limits-and-reproduction",
    "limits-and-reproduction": "writeup.html#limits-and-reproduction", "the-timing-guarantee": "verification.html#timing-proof",
    "protocol-draw-results": "results.html", "maple-bus": "results.html#maple-bus",
    "hardware-and-area": "writeup.html#hardware-and-area", "limits": "writeup.html#limits-and-reproduction", "serial-playground": "#timing",
}


def landing():
    redirects = ('<script>(function(){var m=' + json.dumps(OLD_ANCHORS) + ',h=location.hash.slice(1);'
                 'if(m[h])location.replace(m[h]);})();</script>')
    return (redirects + hero() + stats()
            + '<section class="home-timing" id="timing"><h2>Edge times follow from the program</h2>'
              '<p class="sub">Change byte B and compare the two traces.</p>' + timing_demo() + '</section>'
            + protocol_row())


# ---------------------------------------------------------------- verification

def evidence_rows():
    return [
        ("Pad-timing proof (induction)",
         f"Two whole chips compared at their output pads. On all {t('pad-outputs')} protocol outputs, "
         f"{escape(STORY_SHORT[:-1].lower())}, for runs of any length. {t('pad-neg')} negative checks must each produce a counterexample.",
         "Clock-to-pad delay and glitches on the routed chip; the SPI MISO pin; the memories.", run("pad-run", "CI run")),
        ("Firmware proofs (bounded)",
         f"{t('firmware-proofs')} shipped programs (UART transmit and receive, SPI, I2C, Ethernet, WS2812, IrDA, SENT) produce exactly the "
         "line their protocol requires, for any data. Planted program bugs are caught.",
         "Runs longer than one or two frames; other programs.", source("formal/prog/run.sh", "Runner")),
        ("Lockstep against the model",
         f"RTL equals the Python model on every clock: {t('lockstep-ci')} in every CI run, and {t('long-clocks')} random clocks in the long run.",
         "A mistake shared by the model and the RTL; the SPI interface.", run("long-run", "Long run")),
        ("Chip tests over SPI",
         f"{t('chip-tests-pass')} tests pass, 1 optional test skipped. They run real firmware on the whole chip through the SPI pins against separately written device models.",
         "The device models are the project’s own.", run("test-run", "CI run")),
        ("Mutation testing", f"Tool-chosen: {t('mutate-yosys')} RTL mutants killed; of the {t('mutate-survivors')} survivors, "
         f"{t('mutate-equivalent')} cannot change behaviour and {t('mutate-gaps')} were test gaps, now covered. "
         f"Hand-written: {t('mutants')} planted bugs caught.",
         "Hand-written bugs come from the same authors as the tests.", run("mutate-run", "Tool-chosen run") + " · " + source("test/mutate.py", "Hand-written mutants")),
        ("Layout read back from the GDS",
         f"KLayout extracts the submitted GDS from its shapes: {t('layout-eq-nets')} nets and {t('layout-eq-instances')} instances match the "
         f"sign-off netlist, and the read-back netlist is proved equal to the RTL ({t('layout-eq-checks')} checks). Planted layout faults caught: {t('layout-eq-faults')}.",
         "LibreLane's own LVS extracts from the DEF, not the GDS, and treats standard cells as black boxes; this check exists for that gap.",
         run("layout-eq-run", "Run") + " · " + source("docs/layout-eq.md", "Method")),
        ("Gates equal RTL; gate-level simulation",
         f"The routed netlist is sequentially equivalent to the RTL ({t('eq-points')} comparison points). With SDF delays at "
         f"{t('signoff-clock')}, the chip tests pass at the slow, typical and fast corners: {t('gl-timed-count')} (the {t('chip-tests')} chip tests less the 3 long bit-error-rate tests, 2 RTL-only probes and the opt-in VGA frame test).",
         "Three long bit-error-rate tests; the SRAM macros' internal timing beyond their own models.", run("gl-timed-run", "Timed run") + " · " + run("eq-run", "Equivalence run")),
        ("Blind protocols (sigrok)",
         f"{t('blind-strict')} of sigrok’s logic-level decoders ({t('blind-split')}) passed blind on the reference model; Round 3: {t('round3')}, "
         f"no rule broken. Draws 1 and 2 rerun through the SPI pins on the RTL: {t('draw-rtl-total')}.",
         "Receivers and real devices. The agents could read the decoder source.", '<a href="results.html">Results</a>'),
        ("FPGA board (Basys 3)",
         f"Self-tests pass; VGA runs on a monitor; the reflex band is {t('reflex-band')} wide under every traffic case; "
         f"the bridge kept {t('bridge-board')} frames in a 120 ns band.",
         "Silicon. A 5 ns sampling probe, not a scope.", '<a href="#on-the-board">Below</a>'),
        ("Layout sign-off", f"Setup and hold met at {t('signoff-clock')} on the routed tile; slow-corner setup margin "
         f"{t('signoff-slack')}. Firmware and documents assume {t('run-clock')}.", "Measured timing; static timing analysis is a model.", run("signoff-run", "gds run")),
    ]


def evidence_table():
    body = "".join(f'<tr><th scope="row">{m}</th>' + labelled([shows, gap, link], ["Shows", "Does not cover", "Record"]) + '</tr>'
                   for m, shows, gap, link in evidence_rows())
    return ('<div class="card tw"><table class="evidence stack"><thead><tr><th scope="col">Method</th><th scope="col">Shows</th>'
            '<th scope="col">Does not cover</th><th scope="col">Record</th></tr></thead><tbody>' + body + '</tbody></table></div>')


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
    extra = ('<ul class="limits"><li>Timed gate level leaves out three long bit-error-rate tests; the SRAM macros run untimed (Icarus cannot read their SDF entries). '
             + run("gl-timed-run", "Timed run") + '</li><li>The lockstep test is only as good as the model, which was written from the same specification.</li></ul>')
    return (limits_list() + extra + '<p><a href="results.html#draws-on-the-chip">FlexRay and LFAST on the chip</a> · '
            + source("docs/verification.md", "Full verification records") + '</p>')


def on_the_board():
    from board import numbers
    b = numbers()
    w = lambda band: f'{band["width_ns"]:.1f} ± {band["width_sd_ns"]:.1f} ns'
    probe = rev_source("board-probe-rev", "docs/board-probe.md", "Probe method and wiring")
    fix = f'<a href="{REPO}/commit/{N["vga-fix-rev"]}">fix</a>'
    return f'''<p>The same chip RTL as the layout runs on a Basys 3 FPGA board at 50 MHz. {t("board-bringup", "The host reads the chip ID (0x5045) and the clock (50.000 MHz), and every on-chip self-test passes: UART loopback, record and replay (24 edges, every interval exact), USB loopback and Ethernet loopback.")} {run("fpga-run", "Bitstream build")}</p>
<p>Timing was measured with a XIAO RP2040 whose PIO samples the pins every 5 ns. It is a sampled edge timer, not a scope: it reports whole samples of a logic level, not voltages or rise times. {probe}</p>
<p><b>Reflex.</b> Predicted: a band one clock (20 ns) wide whatever the host does. Measured: {t("reflex-none", w(b["none"]))} with no traffic, {t("reflex-hammer", w(b["hammer"]))} with the host hammering the chip. <a href="writeup.html#measured-on-a-real-board">Charts and method</a></p>
<p><b>Bridge.</b> {t("bridge-board")} DMX frames reached the WS2812 output inside the predicted 120 ns window (spread {t("bridge-width", w(b["bridge"]))}). <a href="writeup.html#measured-on-a-real-board">Bridge chart</a></p>
<div class="tw"><table class="stack"><thead><tr><th>Test on the board</th><th>Result</th></tr></thead><tbody>
<tr><td data-label="Test">Bit-error test through the on-chip loopback, PRBS-7 and PRBS-15 at 142 kbit/s</td><td data-label="Result">{t("board-bert", "131 million bits, 0 errors")}</td></tr>
<tr><td data-label="Test">Timing X-ray: the UART receiver hit with glitches, compared with the prediction from its program</td><td data-label="Result">{t("board-xray", "0 of 20,153 cells differ")}</td></tr>
<tr><td data-label="Test">10 protocols captured on the probe and decoded by <code>sigrok-cli</code> (UART ×3, WS2812, CAN ×2, DMX and NEC replayed, 1-Wire and DALI push-pull copies)</td><td data-label="Result">{t("board-captures", "same decode as the stand-in; 1,615 of 1,616 edges within one sample of the model. WS2812 low times were outside the datasheet windows: fixed in firmware (d41a6622), board not yet recaptured")} {run("board-capture-run", "sigrok run")}</td></tr>
<tr><td data-label="Test">Sound-card mode: a full song played from the board, recorded on the probe</td><td data-label="Result">{t("board-dac", "0.98 correlation with the stream sent")}</td></tr>
</tbody></table></div>
<p>{t("board-finding", "The board found three bugs, all in the host tool and all fixed, and no chip faults.")} <a href="{REPO}/commit/3da348f2">X-ray fix</a> · {fix.replace(">fix<", ">Exit fix<")} · <a href="{REPO}/tree/4777d9f1/docs/board-capture-2026-12-09">Captures</a></p>'''


def verification_page(render):
    # The page's one scroll moment: the evidence ladder, a rung a screen. The static ladder is its fallback.
    hook = scrolly("ladder", '<figure class="hook"><img src="figures/wu-ladder.svg" width="800" height="200" alt="Five steps left to right: model, RTL, '
                   'gates, layout and board, each checked against the one before">'
                   '</figure>' + phone_flow(LADDER, "ladder"))
    hook += '<p class="judges-link"><a href="writeup.html#check-it-yourself">Check it yourself: five commands</a></p>'
    return doc("Verification", "How the chip was checked, what each check shows, and what it does not.", hook,
               [("evidence", "What each check shows"), ("on-the-board", "On the FPGA board"), ("limits", "Limits")],
            chapter("evidence", "What each check shows", '<span id="timing-proof"></span>' + evidence_table())
            + chapter("on-the-board", "On the FPGA board", on_the_board())
            + chapter("limits", "Limits", verification_limits()), next_page("results.html", "protocol results"))


# ---------------------------------------------------------------- results

def rev_source(rev_key, path, label):
    """A source link pinned to a branch commit that is not yet on the lock (marked in sitenums)."""
    return f'<a href="{REPO}/blob/{N[rev_key]}/{path}">{escape(label)}</a>'


GRID_STEPS = [(("draw 1", "draw 2"), "Judged by someone else’s decoder",
               "Usually a project tests its transmitter against its own receiver. Here sigrok’s decoder is the judge: {n} of 20 drawn at random passed."),
              (("sweep",), "The rest of the catalogue", "{n} more passed with no rule broken."),
              (("round 3",), "Round 3", "The 18 protocols the chip already ships, and Z80, rewritten blind: {n} of {n}."),
              (("round 4",), "Round 4", "{n} of the last 8 passed; ir_irmp was not judged (a harness fault). A pass here does not rest on the project’s own reading of a protocol.")]


def coverage_scroll():
    """The Results page's one scroll moment: the same grid, filled in round by round. The plain grid is its fallback."""
    rounds = re.findall(r"<li class=\"[^\"]*\"><b>.*?</b><span>(.*?)</span></li>", coverage_grid())
    stage, steps, keys, done = coverage_grid(), [], [(0, 0)], 0
    order = {}
    for i, (labels, head, line) in enumerate(GRID_STEPS):
        mine = [k for k, r in enumerate(rounds) if r in labels]
        for j, k in enumerate(mine):                     # one square at a time
            order[k] = i + 0.12 + 0.7 * j / len(mine)
        keys += [(i + 0.12, done), (i + 0.82, done + len(mine))]
        done += len(mine)
        steps.append((head, line.format(n=len(mine))))
    assert done == 67 and len(order) == 67, done
    cell = iter(range(len(rounds)))
    def dim(m):
        k = next(cell)
        at = order.get(k, len(GRID_STEPS) - 0.15)        # the one not judged appears last
        return m.group(0)[:-1] + K(o=[(at, 0.14), (at + 0.03, 1)]) + ">"
    stage = re.sub(r'<li class="[^"]*">', dim, stage.replace('class="tap-name"', 'class="tap-name" hidden'))
    judge = ('<p class="sc-judge">Each square is one protocol: <b>a transmitter written blind</b> by a fresh AI agent, '
             'judged by <b>the decoder sigrok’s authors wrote</b>.</p>')
    tally = f'<p class="sc-tally"><b class="big"><span{K(n=keys)}>{done}</span> of {len(rounds)}</b><span class="say">passed blind</span></p>'
    return section("grid", coverage_grid(), f'<div class="sc-head">{tally}{judge}</div>' + stage, steps, track=40)


def coverage_grid():
    """All 68 sigrok logic-level decoders by name, coloured by outcome, with the round that tested each.
    Names and rounds come from the write-up figure's data (docs/figures/wu-coverage-68.svg)."""
    svg = (Path(__file__).parent.parent / "figures/wu-coverage-68.svg").read_text()
    texts = re.findall(r"<text[^>]*>([^<]*)</text>", svg)[1:137]
    cells, counts = [], {"pass": 0, "out": 0, "none": 0}
    for name, rnd in zip(texts[::2], texts[1::2]):
        kind = {"raw only": "out", "not yet": "none", "not judged": "none"}.get(rnd, "pass")
        counts[kind] += 1
        label = {"raw only": "broke a rule", "not yet": "no pass yet"}.get(rnd, rnd)
        kind += " meas" if name in MEASUREMENT else ""
        cells.append(f'<li class="{kind}"><b>{escape(name).replace("_", "_<wbr>")}</b><span>{escape(label)}</span></li>')
    assert len(cells) == 68 and counts["pass"] == 67, counts
    legend = (f'<ul class="legend"><li><i class="sq"></i>Passed blind <b class="lab">{counts["pass"]}</b></li>'
              + (f'<li><i class="sq out"></i>Passed, but the attempt broke a rule <b class="lab">{counts["out"]}</b></li>' if counts["out"] else '')
              + f'<li><i class="sq none"></i>Not judged (ir_irmp, harness fault) <b class="lab">{counts["none"]}</b></li>'
              f'<li><i class="sq meas-key"></i>Measurement decoder, counted apart from protocols</li></ul>')
    return (f'<figure class="coverage named"><ol class="decoders" aria-label="sigrok logic-level decoders and their outcome">{"".join(cells)}</ol>'
            f'{legend}<p class="tap-name" aria-hidden="true">Tap a square for its decoder.</p></figure>')


def results_page():
    tally = ('<div class="scoreline">'
             + stat(f'{t("blind-strict")}', f'of sigrok’s 68 logic-level decoders passed, every transmitter written blind by a fresh AI agent and judged by sigrok’s own decoder on the reference model: {t("blind-split")}')
             + stat(f'{t("round3")}', f'in Round 3: the 18 protocols the project already ships plus Z80, written blind, no rule broken')
             + stat(f'{t("round4")}', f'in Round 4: the 8 decoders still without a strict pass, under Round 3’s isolation')
             + '</div>')
    rules = f'''<span id="how-the-draw-worked"></span><p>sigrok has 68 decoders that read logic signals directly. Each blind attempt gave one of them to one agent. {escape(N["blind-access"])} The host could load firmware and supply data; the firmware had to do the protocol work (one pass, morse, used host help: the host looked up the dot-dash table). sigrok judged the pins of the reference model. {source("stranger/README.md", "Rules and transcripts")} · {source("stranger/SWEEP.md", "The catalogue")}</p>
<p>A decoder counts only if every judge passed it and the attempt broke no rule; repeats after harness faults are not counted.</p>
<div class="collapsibles"><details><summary>Count without the rule check, and what is missing</summary><p>Counting attempts that broke a rule, the total is also {t("blind-raw")}: the five earlier breaches passed again in Round 4 with no rule broken. The one missing is <code>ir_irmp</code>: in Round 4 it was not judged by sigrok-cli because of a harness fault (fixed in <a href="{REPO}/commit/ca510af1">ca510af1</a>). Its follow-up run is reported separately and not counted, as the pre-registration says.</p></details></div>'''
    round3 = f'''<p>Round 3 gave the 18 protocols the project already ships, plus Z80, to fresh programmers in isolated sandboxes, with the project’s own programs for each protocol withheld. The rules and a prediction were published before any agent ran, and a public drand beacon (round {t("round3-drand")}) seeded the judge. Result: {t("round3")} pass every public judge, and no attempt broke a rule. {rev_source("round3-rev", "stranger/ROUND3-RESULTS.md", "Round 3 results")} · {run("round3-run", "sigrok run")}</p>
'''
    round4 = f'''<p>Round 4 gave the 8 decoders still without a strict pass (five whose earlier pass broke an access rule, SWIM and RC-5 after harness faults, and ir_irmp, never attempted) to fresh agents under Round 3’s isolation. The rules were published before any agent ran and a public drand beacon (round {t("round4-drand")}) seeded the judge. Result: {t("round4")} pass sigrok-cli (jitter, pjdl, st7735, cjtag, qi, swim, ir_rc5), with no rule broken; ir_irmp was not judged by sigrok-cli because of a harness fault. {rev_source("round4-rev", "stranger/ROUND4.md", "Round 4 rules")} · {run("round4-run", "sigrok run")}</p>
'''
    fail = f'''<span id="verdicts"></span><span id="why-two-fail"></span><p>Draws 1 and 2 (20 decoders drawn at random) were also rerun on the chip’s RTL, with every host access sent over the SPI pins: {t("draw-rtl-total")} decode. FlexRay and LFAST pass on the reference model and fail on the chip for the same reason. Both need a host word every {t("flexray-clocks")} to 160 clocks; an SPI write takes about {t("spi-write-clocks")}, so the FIFO empties mid-frame. {source("test/stranger_slowhost.py", "Host-rate experiment")} · {run("draw-run", "RTL workflow run")} · {source("stranger/README.md#grades", "Per-decoder grades")}</p>'''
    maple_text = '''<p>Maple uses two wires. Each takes a turn carrying a bit while the other signals when to read it. The frame ends with the exclusive-or (XOR) of its header and payload bytes. The chip has no XOR instruction. The programmer set the CRC polynomial to x⁸ + 1, so shifting the bytes through the checksum unit computes their XOR.</p>'''
    maple_after = f'''<p>The decoder recovered 24 of 24 payload bytes across six frames with no warnings. The functional gate-level trace matched the RTL for all {t("gl-clocks")} clocks. {source("stranger/results-rule8/test2/maple_bus.rtl.json", "RTL result")} · {source("stranger/maple_bus/NOTES.md", "Programmer’s notes")}</p>'''
    under = (f'<p class="grid-note">The 67 are {t("blind-split")}. {t("blind-new")} were new to the chip; {t("blind-shipped")} are protocols it already ships, '
             'rewritten blind in Round 3. All were judged on the reference model’s pins.</p>')
    return doc("Protocol results", "A fresh AI agent wrote a transmitter for each sigrok decoder; sigrok judged it on the reference model.", tally + coverage_scroll() + under,
               [("how-it-works", "How the blind tests work"), ("round-3", "Round 3"), ("round-4", "Round 4"),
                ("draws-on-the-chip", "Draws 1 and 2 on the chip"), ("maple-bus", "Worked example: Maple Bus")],
            chapter("how-it-works", "How the blind tests work", rules)
            + chapter("round-3", "Round 3", round3)
            + chapter("round-4", "Round 4", round4)
            + chapter("draws-on-the-chip", "Draws 1 and 2 on the chip", fail)
            + chapter("maple-bus", "Worked example: Maple Bus", maple_text + maple() + maple_after), next_page("demos.html", "demos"))


# ---------------------------------------------------------------- demos

def quadrant(anchor, name, line, visual, more, href):
    return (f'<article class="quad" id="{anchor}"><header><h2>{name}</h2><a class="more" href="{href}">{more}</a></header>'
            f'<p>{line}</p><div class="vis">{visual}</div></article>')


def demos_page():
    """One screen: three live demos; Audio takes the full second row."""
    video = ('<video class="fill" data-autoloop data-frames="60" muted loop playsinline preload="auto" width="640" height="480" '
             'poster="media/video/title-poster.png" aria-label="Chip video: CHRONIUM over a striped sun, palms either side of a road, a car" '
             'src="media/video/title.mp4"></video>')
    bridge = ('<img src="figures/board-bridge-quad.svg" width="760" height="430" alt="Histogram of 5,000 bridge latencies measured on '
              'the FPGA board, in a band 120 ns wide">')
    audio = ('<div class="listen-mini"><audio id="demo-band" controls preload="metadata" aria-label="Smooth Grooves" '
             'src="media/audio/smooth-grooves-band.mp3"></audio><div data-band="smooth-grooves" data-audio="demo-band" data-compact></div></div>')
    grid = ('<div class="quads three">'
            + quadrant("video", "Video", "640 × 480 VGA from three engines. The chip has no video hardware; the same scene runs on a "
                       f"Basys 3 FPGA board. {source('sw/programs/vga_sync.pasm', 'vga_sync.pasm')}",
                       video, "On the board", "media/board/basys3-vga-clip.mp4")
            + quadrant("bridge", "Bridge", f"DMX512 in, WS2812 out. On the board: {t('bridge-board')} frames inside the predicted window.", bridge, "How it works", f"{REPO}/blob/{REV}/docs/bridge.md")
            + quadrant("audio", "Audio", "Three engines play a band on ten pins. Tap the roll to jump.", audio, "Full piano roll", "listen.html")
            + '</div>')
    return ('<div class="demos-head"><h1 class="phone-title">Demos</h1><p>Three programs on the same three engines.</p></div>'
            + grid + '<span id="maple"></span><span id="on-the-board"></span>' + next_page("reference.html", "reference"))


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
    # The five checks (formerly judges.html) stack as cards on phones.
    markup = re.sub(r'(id="check-it-yourself".*?)(<table>.*?</table>)', lambda m: m.group(1) + stack_table(m.group(2)), markup, count=1, flags=re.S)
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
    markup = stat_tables(markup)
    # On the site, links to the site are relative, and the board charts are the same files as on Verification and Demos.
    markup = markup.replace("https://jeddfadhley.github.io/protocol-emulator-asic/", "")
    markup = markup.replace("figures/wu-board-reflex.svg", "figures/board-reflex.svg").replace("figures/wu-board-bridge.svg", "figures/board-bridge.svg")
    # Image paragraphs become figures; an italic paragraph right after an image is its caption.
    markup = re.sub(r'<p>\s*(<img [^>]*>)\s*</p>\s*<p>\s*<em>((?:(?!</p>).)*?)</em>((?:(?!</p>).)*)</p>',
                    r'<figure class="wu-fig">\1<figcaption>\2\3</figcaption></figure>', markup, flags=re.S)
    markup = re.sub(r'<p>\s*(<img [^>]*>)\s*</p>', r'<figure class="wu-fig">\1</figure>', markup)
    # Detailed timing drawings keep their size on phones and scroll sideways, with a visible cue.
    # Every SVG drawing except the opening one (it gets the same treatment as the hook below); text in them is unreadable when shrunk.
    markup = re.sub(r'<figure class="wu-fig">(<img (?![^>]*wu-claim)[^>]*\.svg"[^>]*>)',
                    r'<figure class="wu-fig scroll-phone"><p class="scroll-cue">Scroll sideways to see the whole drawing →</p><div class="scroller">\1</div>', markup)
    # The first figure is the page's opening visual, shown under the title instead of inside the first section.
    first = re.search(r'<figure class="wu-fig">.*?</figure>', markup, flags=re.S)
    hook = ""
    if first:
        hook = first.group(0).replace('class="wu-fig"', 'class="hook"', 1)
        if ".svg" in hook and "<img" in hook:
            hook = re.sub(r'(<img [^>]*>)', r'<p class="scroll-cue">Scroll sideways to see the whole drawing →</p><div class="scroller">\1</div>', hook, count=1)
            hook = hook.replace('class="hook"', 'class="hook scroll-phone"', 1)
        if "wu-how-it-runs" in hook:
            hook = hook.replace("<figcaption>", phone_flow(HOW_IT_RUNS) + "<figcaption>", 1)
        markup = markup[:first.start()] + markup[first.end():]
        if "wu-claim" in hook:
            # The opening figure becomes a scroll section; the figure itself is its fallback (scrolly.py).
            hook = scrolly("claim", hook)
        # The layout loop: the markdown shows its poster; the site plays the loop (paused under reduced motion).
        loop = re.search(r'<img alt="([^"]*)" src="(media/render/pemu-v5-pixel-loop-(\d+))-poster\.png"\s*/?>', hook)
        if loop:
            alt, stem, width = loop.groups()
            hook = hook.replace('class="hook"', 'class="hook loop"', 1).replace(loop.group(0),
                f'<video data-autoloop data-toggle muted loop playsinline preload="metadata" width="{width}" height="{int(width) * 9 // 16}" '
                f'poster="{stem}-poster.png" aria-description="{alt}"><source src="{stem}.webm" type="video/webm">'
                f'<source src="{stem}.mp4" type="video/mp4"></video>', 1)
    # The layout loop plays in "Hardware and area" in place of the still (owner, 9 Dec). No visible controls:
    # a click, Enter or Space on the video toggles it (report.js); the PDF prints its poster.
    stem = "media/render/pemu-v5-pixel-loop-1280"
    still = re.search(r'<figure class="wu-fig">\s*<img alt="([^"]*)"[^>]*pemu-v5-pixel-exploded-hero-1280\.png[^>]*>\s*<figcaption>(.*?)</figcaption>', markup, flags=re.S)
    if still and "pemu-v5-pixel-loop" not in hook:
        markup = markup.replace(still.group(0),
            '<figure class="wu-fig loop"><video data-autoloop data-toggle muted loop playsinline preload="metadata" width="1280" height="720" '
            f'poster="{stem}-poster.png" aria-description="{still.group(1)}"><source src="{stem}.webm" type="video/webm">'
            f'<source src="{stem}.mp4" type="video/mp4"></video><figcaption>{still.group(2)} '
            '<a class="tour-cta" href="tour.html">Take the layout tour</a></figcaption>', 1)
    lead = (subtitle or "How the chip works and how it was checked.") + ' <a href="writeup.pdf">PDF</a>'
    return doc("Write-up", lead, hook, contents,
               f'<article class="writeup">{markup}</article>', next_page("verification.html", "verification"))


def stack_table(body):
    """A record table becomes labelled cards on phones (the "Check it yourself" table)."""
    heads = re.findall(r"<th>(.*?)</th>", body)
    def label(row):
        cells = re.findall(r"<td>(.*?)</td>", row.group(0), re.S)
        return "<tr>" + labelled(cells, heads) + "</tr>"
    return re.sub(r"<tr>\s*<td>.*?</tr>", label, body, flags=re.S).replace("<table>", '<table class="stack checks">', 1)


def stat_tables(markup):
    """Write-up tables that are really stat lines become the site's stat blocks (big number in the pixel font, words in
    the sans). The markdown keeps its tables for GitHub. A table that no longer has the expected shape is left alone."""
    def rows(table):
        return [[re.sub(r"\s+", " ", c).strip() for c in re.findall(r"<td>(.*?)</td>", r, re.S)]
                for r in re.findall(r"<tr>\s*<td>.*?</tr>", table, re.S)]
    def configs(m):
        r = rows(m.group(0))
        if not all(len(c) == 2 and re.fullmatch(r"[\d,]+", c[0]) for c in r):
            return m.group(0)
        return f'<p>{m.group(1)}:</p><div class="stats">' + "".join(stat(a, b) for a, b in r) + '</div>'
    markup = re.sub(r'<div class="tw"><table>\s*<thead>\s*<tr>\s*<th>(Of the [\d,]+ shipped program configurations)</th>.*?</table></div>',
                    configs, markup, count=1, flags=re.S)
    def hardware(m):
        r = dict(c for c in rows(m.group(0)) if len(c) == 2)
        slack, checks, mem = r.get("Setup slack at 66 MHz, slow corner", ""), r.get("DRC, LVS, antenna", ""), r.get("Memories", "")
        if not (re.fullmatch(r"\+[\d.]+ ns", slack) and checks.startswith("0, 0, 0; ") and mem.startswith("three 512 × 16 SRAM blocks (programs), one ")):
            return m.group(0)
        return ('<div class="stats">' + stat(slack, "setup slack at 66 MHz, slow corner")
                + stat("0, 0, 0", "DRC, LVS and antenna errors; " + checks.split("; ", 1)[1])
                + stat("4 SRAM blocks", mem) + '</div>')
    return re.sub(r'<div class="tw"><table>\s*<thead>\s*<tr>\s*<th></th>\s*<th></th>\s*</tr>\s*</thead>\s*<tbody>\s*<tr>\s*<td>Memories</td>.*?</table></div>',
                  hardware, markup, count=1, flags=re.S)
