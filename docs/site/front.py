"""Site pages in the Chronium layout: landing, Results, Verification, Demos and Write-up.

Headline numbers come from sitenums.py (one set for every page). Long prose comes from docs/writeup.md,
which is rendered whole on the Write-up page. Text written here is kept short.
"""
import json
from pathlib import Path
import re
from html import escape, unescape

from components import DOCS, REPO, REV, draw_results, maple, maple_figure, playground, source
from scrolly import scrolly
from sitenums import BRIEF_PS2, SCORECARD, COUNT_ENUM, COUNT_GL60, COUNT_GLWIRES, COUNT_SOAK2, SOAK2_LIMIT, LANDING_CONDITION, WHO_AGENTS, WHO_HAD, CLAIM_HOST, CLAIM_ONE, CLAIM_SCOPE, COUNT_DECODERS, COUNT_MUTATION, COUNT_TESTS, LANDING_IS, QUALIFYING, STORY_CLAIM, BLIND_HEADLINE, BLIND_RTL, BLIND_SUBLINE, COVERED_SENTENCE, LIMITS, MEASUREMENT, N, STORY_CONDITION, LANDING_WHAT, STORY_LINE, STORY_SENTENCE, STORY_SHORT, IR_SUMMARY, TIMING_ABOVE, TIMING_CLAIM, run, t

bridge_source = source  # the bridge is on the lock commit


def labelled(cells, headers):
    """Table cells with data-label, so narrow screens can show each row as a card."""
    plain = [escape(unescape(re.sub(r"<[^>]+>", "", h))) for h in headers]   # a heading may hold a link (judges page)
    return "".join(f'<td data-label="{h}">{c}</td>' for c, h in zip(cells, plain, strict=True))


def chapter(anchor, heading, body, sub="", label=""):
    return (f'<section class="chapter" id="{anchor}">' + (f'<p class="label">{label}</p>' if label else '')
            + f'<h2>{heading}</h2>' + (f'<p class="sub">{sub}</p>' if sub else '') + f'<div class="body">{body}</div></section>')


def title(heading, intro=""):
    return f'<header class="extra-title"><h1>{heading}</h1>' + (f'<p class="intro">{intro}</p>' if intro else '') + '</header>'


def toc(items):
    """Contents list: a slim sticky side column on wide screens, a collapsed list on phones."""
    links = "".join(f'<li><a href="#{a}">{h}</a></li>' for a, h in items)
    return links


def doc(heading, lead, hook, contents, body, after="", hero="", story=""):
    """Inner page: title, one plain sentence and a visual first; contents beside the text, never first.
    hero: a picture under the title, both at the full page width above the two columns (the write-up)."""
    links = toc(contents)
    side = f'<aside class="side"><nav aria-label="On this page"><p>On this page</p><ol>{links}</ol></nav></aside>' if contents else ""
    fold = (f'<details class="toc-fold"><summary>On this page</summary><ol>{links}</ol></details>') if contents else ""
    head = f'<header class="doc-head"><h1>{heading}</h1><p class="lead">{lead}</p>{hero}</header>'
    if story:
        # Let readers jump to evidence before the interactive figure.
        hook, fold = story + fold + hook, ""
    if hero:
        return (f'<div class="wu-hero">{head}</div><div class="doc">{side}<div class="doc-main">{hook}{fold}{body}{after}</div></div>')
    return f'<div class="doc">{side}<div class="doc-main">{head}{hook}{fold}{body}{after}</div></div>'


def phone_flow(steps, cls=""):
    """A vertical, legible stand-in for a wide figure on phones: [(title, detail)] joined by arrows. Hidden on wide screens."""
    return (f'<ol class="phone-flow {cls}" aria-hidden="true">' + "".join(f'<li><b>{a}</b><span>{b}</span></li>' for a, b in steps) + '</ol>')


LADDER = [("Model", "the spec, in Python, from the manual"), ("RTL", "Verilog; matches the model every clock"),
          ("Gates", "routed netlist; 2,813 of 2,813 points equal"), ("Layout", "routed chip; read back from the GDS and proved equal to the RTL"),
          ("Board", f"Basys 3 FPGA; nine protocols met real devices; Round 8: {N['round8']} blind transmitters decode")]
HOW_IT_RUNS = [("Host", "computer or microcontroller"), ("SPI, 4 pins", "loads the programs once"),
               ("Chronium", "engines 0, 1 and 2 each run their own program"), ("20 pins", "to the device or wire (UART, USB, ...)")]


def stat(big, say, sub=""):
    """The site's one stat block: a big number or statement in the pixel font, an optional sub-line, its explanation in
    the sans under it."""
    return f'<div class="stat"><p class="big">{big}</p>' + (f'<p class="stat-sub">{sub}</p>' if sub else '') + f'<p class="say">{say}</p></div>'


def scorecard_html(compact=False):
    """The five-number scorecard (sitenums.SCORECARD), the same block on the landing and judges pages and, as markdown,
    in README.md and docs/judges.md. Each number keeps its basis in the muted line under it; the landing (compact) drops it,
    and drops the entries marked landing=False."""
    def card(e):
        ev = f'<a href="{REPO}/blob/{REV}/{e["link"]}">Evidence →</a>'
        tail = (f'<p class="say">{escape(e["say"])} {ev}</p>' if compact else
                f'<p class="say">{escape(e["say"])}</p><p class="basis">{escape(e["basis"])} {ev}</p>')
        return f'<div class="stat"><p class="lab">{escape(e["head"])}</p><p class="big">{t(e["key"], e["big"])}</p>{tail}</div>'
    items = "".join(card(e) for e in SCORECARD if not compact or e.get("landing", True))
    return f'<section class="scoreline scorecard" id="scorecard" aria-label="Scorecard">{items}</section>'


def next_page(url, label):
    return f'<p class="next-page"><a href="{url}">Next: {escape(label)} <span aria-hidden="true">→</span></a></p>'


# ---------------------------------------------------------------- landing

def hero():
    """Lead with the programmable hardware, then state what the timing proof requires."""
    return f'''<div class="hero"><div class="hero-text">
<p class="lab entry">Jane Street × Tiny Tapeout</p>
<h1 class="pix">Chronium</h1>
<p class="desc">{escape(LANDING_WHAT)}</p>
<p class="lede">In a blind test, AI agents new to the project wrote transmitters for sigrok’s logic decoders, working from the manual and the programming tools. {t("round5")} passed every check.</p>
<p class="hero-limits">Results come from simulation and an FPGA board, not silicon, and the timing proof covers {t("timing-fixed")} of the {t("timing-writers")} programs that drive pins.</p>
<p class="hero-actions"><a class="pix-btn" href="judges.html">Submission summary (5 min)</a>
<a class="pix-btn secondary" href="writeup.html">Read the write-up</a></p>
<p class="hero-status">FPGA · No silicon yet · <a href="playground/index.html">Playground →</a></p></div>
<figure class="hero-claim"><a href="figures/wu-claim-hero.svg" aria-label="Enlarge the UART timing comparison"><img src="figures/wu-claim-hero.svg" width="600" height="446" fetchpriority="high" decoding="async"
alt="Two programs send 0x55 and 0x0F. The branching example runs up to 400 ns late. With Chronium’s shipped UART transmitter, six edges disappear and none shifts."></a>
<figcaption><span class="big">{escape(STORY_SHORT)}</span> {escape(LANDING_CONDITION)} Top: branching on data makes edges late. Bottom: Chronium’s UART keeps every edge on its tick.</figcaption></figure></div>'''


def usb_point():
    return ('<figure class="home-usb"><a href="writeup.html#usb-keyboard">'
            '<img src="media/board/usb-keyboard-mac-textedit.png" width="908" height="666" loading="lazy" decoding="async" '
            'alt="The Chronium name and a chip drawn in ASCII art by the FPGA in a Mac text editor"></a>'
            '<figcaption><p>The FPGA typed this as a low-speed USB keyboard. Host software supplied the descriptors and key codes.</p>'
            '<a href="writeup.html#usb-keyboard">Watch the keyboard test →</a></figcaption></figure>')


LOOP = "media/render/pemu-v5-pixel-loop-1280"


def layout_band():
    """The signed-off layout with its caption and the tour button.
    A click, Enter or Space on the loop toggles it (report.js); it stays on its poster under reduced motion."""
    return ('<figure class="layout-band" aria-label="The layout">'
            f'<video data-autoloop data-toggle muted loop playsinline preload="none" width="1280" height="720" poster="{LOOP}-poster.png" '
            'aria-description="Pixel-art view of the signed-off layout, drawn from the GDS: metal layers lifted apart above the cells and the four SRAM blocks">'
            f'<source src="{LOOP}.webm" type="video/webm"><source src="{LOOP}.mp4" type="video/mp4"></video>'
            f'<figcaption class="band-cap"><p>The signed-off IHP 130 nm layout has three engines and four memories. This animation uses the actual GDS layers.</p>'
            '<a href="tour.html">Take the layout tour →</a></figcaption></figure>')


def stats():
    """One cohort across three tests. The FPGA ran a 37-attempt subset; Round 7c, judged by both judges, is its result of record."""
    tests = [
        ("blind-new-pass", "Python model", "Counted after retries. Each transmitter had to satisfy the decoder and the test rules.", "how-it-works", "Test rules"),
        ("rtl-new-pass", "Model and RTL", "Passed both tests. The Verilog rerun used the SPI pins. Three of the model passes failed here.", "draws-on-the-chip", "Why three failed"),
        ("round7c-new", "FPGA subset", f"Passed both judges on a Basys 3 board in Round 7c, the first complete run. A partial rerun after a wiring fix, 7d, passed {t('round7d-new')}. The 26 include ir_irmp.", "round-7", "Board record"),
    ]
    items = "".join(stat(t(key), f'{say} <a href="evidence.html#{anchor}">{label}</a>', title)
                    for key, title, say, anchor, label in tests)
    return f'''<section class="home-tests"><h2>Can it learn a new protocol?</h2>
<p>The test covered transmitters for {t("blind-new-count")} sigrok decoders with no existing Chronium program.
The targets included {t("blind-new")}. <a href="evidence.html#blind-tests">Compare all results →</a></p>
<div class="stats">{items}</div></section>'''


def protocol_row():
    return f'''<section class="proto" id="protocols"><h2>A real layout, running on an FPGA</h2>
<p>The chip ships {t("programs")} programs for {t("protocols")} protocols. Blind agents’ programs added {t("rtl-protocols-blind-only")} more, so {t("rtl-protocols")} real-world protocols run on the chip design.
<a href="new-protocols.html#every-program-with-its-size">Browse the programs →</a></p>
<div class="hardware">{layout_band()}{usb_point()}</div></section>'''


def limits_list():
    """The canonical four limits (sitenums.LIMITS), the same words on every page."""
    return '<ul class="limits">' + "".join(f"<li>{escape(l)}</li>" for l in LIMITS) + '</ul>'


# Old links into the former single long page. index.html sends these hashes to their new pages.
OLD_ANCHORS = {
    "evidence": "evidence.html", "verification": "evidence.html", "reproduce": "writeup.html#check-it-yourself",
    "limits-and-reproduction": "writeup.html#what-it-does-not-do", "the-timing-guarantee": "evidence.html#timing-proof",
    "protocol-draw-results": "evidence.html#blind-tests", "maple-bus": "writeup.html#can-it-learn-a-new-protocol",
    "hardware-and-area": "writeup.html#hardware-and-area", "limits": "writeup.html#what-it-does-not-do", "serial-playground": "playground/index.html", "timing": "playground/index.html",
}


def landing():
    redirects = ('<script>(function(){var m=' + json.dumps(OLD_ANCHORS) + ',h=location.hash.slice(1);'
                 'if(m[h])location.replace(m[h]);})();</script>')
    # Owner's site review (10 Dec): the interactive timing figure repeated the hero figure and is gone from this page.
    # It lives in the playground, one button away.
    return redirects + hero() + scorecard_html(compact=True) + protocol_row()


# ---------------------------------------------------------------- scope figures (lab session, 10 Dec)

SCOPE_ALT = {
    "grid": "Two scope traces with infinite persistence. Top, a tone program the timing tool flags: edges at irregular positions. "
            "Bottom, the UART transmitter: every edge on a line a whole number of 8.64 microsecond bit times after the trigger, nothing between",
    "zoom": "The UART edge at 86.4 microseconds, ten bit times after the trigger, at 5 ns per division: rising and falling traces cross as one thin line",
    "reflex": "Three scope panels, no host traffic, heavy host traffic, program memory rewritten: in each, Chronium's answer rises inside the same band one clock wide",
}
# Scope captions on the page: one plain sentence of what you see (owner's site review, rounds 1 and 2). The measurement
# details (instrument, persistence, how each trace was drawn, what is inferred) are scope_figs.copy()'s caption, shown in a
# "How measured" fold under it, and in docs/verification.md, "Lab session, 10 December: every result".
SCOPE_SAY = {
    "grid": "Redrawn from a Rohde & Schwarz RTB2004’s saved data and screenshots. Top: a tone whose edges follow the note. Bottom: a UART, every edge on its 8.64 µs grid.",
    "zoom": "Traced from a Rohde & Schwarz RTB2004 screenshot. One grid line at 5 ns per division: rising and falling edges cross as one thin line.",
    "reflex": "Traced from Rohde & Schwarz RTB2004 screenshots. Chronium’s answer rises inside the same one-clock band in all three traffic cases.",
}
FIGS = Path(__file__).resolve().parent.parent / "figures"


def svg_size(path):
    found = re.search(r'<svg[^>]*?\sviewBox="0 0 ([\d.]+) ([\d.]+)"', path.read_text()[:2000])
    return found.groups()


def phone_picture(markup):
    """Every figures/scope-NAME.svg picture, the reflex chart, the nine-protocol tiles and the block diagram get their figures/NAME-phone.svg twin
    below 820 px."""
    def one(m):
        phone = FIGS / (m[1] + "-phone.svg")
        if not phone.is_file():
            return m[0]
        w, h = svg_size(phone)
        return f'<picture><source media="(max-width:820px)" srcset="figures/{m[1]}-phone.svg" width="{w}" height="{h}">{m[0]}</picture>'
    return re.sub(r'<img [^>]*?src="figures/(scope-[a-z]+|wu-board-reflex|wu-nine-real|v5-block-diagram)\.svg"[^>]*>', one, markup)


def scope_figure(name):
    """One scope figure with its headline, why-it-matters line and caption (docs/site/scope_figs.py copy())."""
    from scope_figs import DATA, copy
    head, why, caption, _ = copy(json.loads(DATA.read_text()))[name]
    w, h = svg_size(FIGS / f"scope-{name}.svg")
    img = f'<img src="figures/scope-{name}.svg" width="{w}" height="{h}" decoding="async" alt="{escape(SCOPE_ALT[name])}">'
    return (f'<p class="scope-head"><b>{escape(head)}.</b> {escape(why)}</p>'
            f'<figure class="scopefig">{phone_picture(img)}<figcaption>{escape(SCOPE_SAY[name])}</figcaption></figure>'
            f'<details class="how-measured"><summary>How measured</summary><p>{escape(caption)}</p></details>')


# ---------------------------------------------------------------- verification

def evidence_detail():
    """Every row in full: what the check shows and what it leaves out, with all the numbers. On the page this sits in each
    cell's "More" fold, under the one plain sentence from EVIDENCE_PLAIN."""
    return [
        ("Pad-timing proof (induction)",
         f"Two whole chips compared at their output pads. On all {t('pad-outputs')} protocol outputs, "
         f"the instants at which a pin can change are the same for all data (the data only chooses whether it changes), for runs of any length, "
         f"whenever branches and waits decide the same way. {t('pad-neg')} negative checks must each produce a counterexample.",
         "Clock-to-pad delay, glitches, SPI MISO and the memories. The general proof assumes matching branch and wait decisions.",
         run("pad-run", "Pad proof")),
        ("Per-program proofs",
         f"The solver proved {t('ni-all-pass')} qualifying programs end to end without assuming their branch and wait decisions agree. The proofs cover dac, dshot, i2s, irda_tx, irda_tx_min, sd_cmd, uart_tx, uart_tx_min and ws2812. "
         f"That run left the other {t('ni-all-unknown')} inconclusive; a declared follow-up proved {t('ni-all2-pass')} of them (pdm_mic, prbs_tx, reflex, spi_fast, spi_master, vga_pixels, vga_plasma, vga_sync) with added helper invariants that are themselves proved.",
         "Which programs qualify comes from the tested, unproved timing tool. The follow-up's helpers were chosen after reading why induction failed.",
         run("ni-all-run", "Program proofs") + " · " + f'<a href="{REPO}/blob/main/docs/ni-all-results.md">Per-program results</a>' + " · " + f'<a href="{REPO}/blob/main/formal/niall/RULES.md">Rules</a>'
         + " · " + run("ni-all2-run", "Follow-up proofs") + " · " + f'<a href="{REPO}/blob/main/docs/ni-all2-results.md">Follow-up results</a>'),
        ("Firmware proofs (bounded)",
         f"{t('firmware-proofs')} shipped programs (UART transmit and receive, SPI, I2C, Ethernet, WS2812, IrDA, SENT) produce exactly the "
         "line their protocol requires, for any data. Planted program bugs are caught.",
         "Runs longer than one or two frames; other programs.", source("formal/prog/run.sh", "Runner")),
        ("Timing tool (exhaustive check)",
         escape(COUNT_ENUM) + f" The six sets hold {t('enum-programs')} short programs, each in several layouts and settings. "
         f"The model ran {t('enum-runs')} times to compare them.",
         "Longer programs and other instruction sets. The tool is tested, not proved. The model's world is fixed test environments, not a real bus.",
         " · ".join(run(f"enum-run-{a}", a) for a in ("fb", "regs", "prov", "full", "reduced", "micro")) + " · " + source("docs/timing-soundness.md", "Method")),
        ("Lockstep against the model",
         f"RTL equals the Python model on every clock: {t('lockstep-ci')} in every CI run, and {t('long-clocks')} random clocks in the long run.",
         "A mistake shared by the model and the RTL; the SPI interface.", run("long-run", "Long run")),
        ("Chip tests over SPI",
         escape(COUNT_TESTS) + " They run real firmware on the whole chip through the SPI pins against our own device models, each written from its protocol's spec.",
         "The device models are the project’s own.", run("test-run", "CI run")),
        ("Mutation testing", escape(COUNT_MUTATION) + f" Of the {t('mutate-survivors')} survivors, "
         f"{t('mutate-equivalent')} cannot change behaviour (12 proved, 3 argued) and {t('mutate-gaps')} were test gaps, now covered. "
         f"Hand-written: {t('mutants')} planted bugs caught.",
         "Hand-written bugs come from the same authors as the tests.", run("mutate-blind-run", "Declared run") + " · " + run("mutate-run", "Run after the 5 tests") + " · " + source("test/mutate.py", "Hand-written mutants")),
        ("Layout read back from the GDS",
         f"KLayout extracts the circuit from the signed-off GDS: {t('layout-eq-nets')} nets and {t('layout-eq-instances')} instances match the "
         f"sign-off netlist, and the read-back netlist is proved equal to the RTL ({t('layout-eq-checks')} checks). Planted layout faults caught: {t('layout-eq-faults')}.",
         "LibreLane's own LVS extracts from the DEF, not the GDS, and treats standard cells as black boxes; this check exists for that gap.",
         run("layout-eq-run", "Run") + " · " + source("docs/layout-eq.md", "Method")),
        ("Gates equal RTL; gate-level simulation",
         f"The routed netlist is sequentially equivalent to the RTL ({t('eq-points')} comparison points). With cell delays from the sign-off SDF at "
         f"{t('gl-timed-clock')} (20 ns clock), the chip tests pass at the slow, typical and fast corners: {t('gl-timed-count')}. That is the {t('chip-tests')} chip tests less the 3 long bit-error-rate tests, 2 RTL-only probes and the opt-in VGA frame test."
         + f" At {t('signoff-clock')} (15.15 ns clock): {t('gl-timed-66-count')} at all three corners (a later test list, with three more tests)."
         + f" All {t('glp-programs')} full programs ({t('programs')} shipped less 4 shortened variants) equal the model on every output pin except SPI MISO, on every clock ({t('glp-jobs')} jobs, typical corner). Reset released at every 0.1 ns of the clock: {t('reset-sweep')} come up correctly, on the RTL and on the timed gates."
         + f" {escape(COUNT_GL60)} {escape(COUNT_GLWIRES)}",
         f"Whether the layout meets a clock speed. In the three-corner chip suite the SRAM macros are untimed, and there are no wire (interconnect) delays and no setup/hold checks. The full suite with wire delays ran at one corner at 50 MHz, with untimed memories. A separate <a href=\"{REPO}/blob/{REV}/docs/gl-claim.md\">three-corner timing experiment</a> varied data for all 17 qualifying programs. Speed rests on static timing analysis. Three long bit-error-rate tests. The reset sweep shows that flip-flops may leave reset on different clocks; it cannot show metastability, and the Tiny Tapeout multiplexer does not synchronise reset.", run("gl-timed-run", "Timed run") + " · " + run("glp-run", "Programs and reset run") + " · " + run("gl-timed-66-run", "66 MHz run") + " · " + run("gl60-run", "60 MHz run") + " · " + run("glw-run", "Wire-delay run") + " · " + run("eq-run", "Equivalence run")),
        ("New protocols (sigrok)",
         f"{t('blind-total')}: {escape(BLIND_HEADLINE)} {escape(BLIND_SUBLINE)} {escape(BLIND_RTL)}"
         + f" {run('rtl-all68-run', 'RTL run')}",
         f"Real devices. The agents could read the decoder source and run the judge. On the RTL over SPI, 65 of the 68 decode. Receivers were tested separately: in a kit-only blind round, {t('receive-pass')} of {t('receive-drawn')} drawn protocols were received exactly on the model and the RTL, judged against hidden signals checked by sigrok.",
         '<a href="#blind-tests">Blind tests</a> · ' + source("stranger/ROUND5-RESULTS.md", "Round 5") + ' · '
         + source("docs/protocol-coverage.md", "Protocol coverage") + ' · ' + source("docs/spec-judges.md", "Spec judges")),
        ("FPGA board (Basys 3)",
         f"Self-tests pass; VGA runs on a monitor; the reflex band is {t('reflex-band')} wide under every traffic case, except 8 of 20,000 edges during program writes, one clock later; "
         f"the bridge kept {t('bridge-board')} frames in a 120 ns band (position corrected by one clock after the run). "
         + escape(COUNT_SOAK2),
         "A 5 ns sampling probe; scope screenshots and single captures from one lab session, with no event counts. " + escape(SOAK2_LIMIT),
         '<a href="bench.html">Real-device record</a> · ' + source("docs/lab-2026-12-14.md", "Lab record") + ' · ' + source("docs/verification.md#lab-session-10-december-every-result", "10 Dec session")),
        ("Layout sign-off", f"Passes the template STA at {t('signoff-clock')} (generic I/O constraints, one RC corner) on the routed {t('tile')}; slow-corner setup margin "
         f"{t('signoff-slack')}. {TIMING_CLAIM} Input hold is negative ({t('input-hold')} slow) if an input may change at the clock edge; every input pin enters a "
         f"two-flop synchroniser, so a change moves by at most one clock. About 30% of standard-cell area is repair buffers, mostly hold fixing against 0.5 to 0.7 ns clock skew. "
         f"Power is about {t('power-typ')} at 50 MHz, estimated from gate-level activity. The flow’s vectorless figure at 66 MHz, which assumes no workload, is 17.9 mW typical and 22.3 mW at the fast corner. {IR_SUMMARY} The chip is run at {t('run-clock')}; the competition FAQ says "
         '<a href="https://blog.janestreet.com/protocol-emulator-asic-competition/">“Tiny Tapeout has confirmed 60 MHz is OK”</a>.', TIMING_ABOVE + " Not covered: real pad loads and delays. The 60 MHz figures are from a local run of the same script. Static timing analysis is a model.", run("signoff-run", "gds run") + " · " + run("sdc-run", "Constraints and IR run") + " · " + source("docs/v5-layout-notes.md", "Sign-off table")),
    ]


# One plain sentence a cell, the headline number first (owner's site review, 10 Dec: "make it actually human readable").
# (what the check shows, what it does not cover). The full text of each cell is evidence_detail(), in a "More" fold.
def evidence_plain():
    return [
        (f"{escape(CLAIM_ONE)} Proved on all {t('pad-outputs')} protocol outputs, in runs of any length, when branches and waits ignore the data.",
         f"The {t('timing-flagged')} programs flagged by the assembler, pad delay, glitches, SPI MISO and the memories."),
        (f"The solver proved all {t('ni-proved-total', N['ni-proved-total'].split()[0])} qualifying programs end to end, {t('ni-all-unknown')} of them in a declared follow-up.",
         "Which programs qualify comes from the tested, unproved timing tool."),
        (f"{t('firmware-proofs')} shipped programs produce exactly the line their protocol requires, for any data.",
         "Runs longer than two frames, and the other programs."),
        (f"{t('enum-variants')} short program variants were checked, and data moved no pin change in any the tool passed.",
         f"Longer programs. The tool could not finish {t('enum-incomplete')} variants, which count as not qualified."),
        (f"{t('long-clocks')} random clocks, and the RTL equals the Python model on every one.",
         "A mistake shared by the model and the RTL."),
        (f"{t('chip-tests-pass')} chip tests pass on the RTL, and 1 optional test is skipped. They run real firmware through the SPI pins.",
         "The device models are the project’s own."),
        (f"{t('mutate-blind')} bugs planted by a tool were caught in the run declared in advance. {t('mutate-yosys')} are caught on the final RTL, with 5 tests added.",
         "Hand-written bugs come from the same authors as the tests."),
        (f"{t('layout-eq-nets')} nets, read back from the signed-off layout file, match the sign-off netlist.",
         "The SRAM blocks are black boxes."),
        (f"{t('eq-points')} of {t('eq-points')} comparison points are equal between the routed gates and the RTL.",
         "Speed, which rests on static timing. The full suite with wire delays ran at one corner at 50 MHz."),
        (f"In Round 5, {t('round5')} transmitters written blind passed every judge (the model, sigrok-cli and the RTL) with no host help.",
         f"Real devices. Receivers, tested in smaller rounds ({t('receive-pass')} of {t('receive-drawn')} in the receive test). One AI family set, wrote and reviewed the tasks."),
        (f"All nine competition protocols exchanged data with real devices. Blind transmitters replayed from the pins: {t('round8')} in Round 8. The reaction-time band is {t('reflex-band')}, one clock.",
         "Silicon. The FPGA uses its own memories in place of the chip’s. PS/2’s result of record is a FAIL."),
        (f"{t('run-clock')} is the guaranteed clock, and every setup check passes there under our own constraints.",
         "Faster clocks, where our own constraints can miss, and real pad loads."),
    ]


def evidence_rows():
    """(method, shows, does not cover, record): one plain sentence a cell."""
    # Evidence page (site review, 15 Dec): one plain sentence a cell, no folds; the full text is docs/verification.md.
    return [(m, f'<p>{p}</p>', f'<p>{q}</p>', link)
            for (m, shows, gap, link), (p, q) in zip(evidence_detail(), evidence_plain(), strict=True)]


def evidence_table():
    def mark(method):
        anchors = {"New protocols": "blind-rules", "Timing tool": "tool-tests", "Gates equal": "timed-gates"}
        return next((f' id="{anchor}"' for prefix, anchor in anchors.items() if method.startswith(prefix)), "")
    body = "".join(f'<tr{mark(m)}><th scope="row">{m}</th>' + labelled([shows, gap, link], ["Shows", "Does not cover", "Record"]) + '</tr>'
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
             + run("gl-timed-run", "Timed run") + '</li><li>' + escape(SOAK2_LIMIT) + '</li><li>The lockstep test is only as good as the model, which was written from the same specification.</li></ul>')
    return (limits_list() + extra + '<p>'
            + source("docs/verification.md", "Full verification records") + '</p>')


def on_the_board():
    from board import numbers
    b = numbers()
    w = lambda band: f'{band["width_ns"]:.1f} ± {band["width_sd_ns"]:.1f} ns'
    probe = rev_source("board-probe-rev", "docs/board-probe.md", "Probe method and wiring")
    fix = f'<a href="{REPO}/commit/{N["vga-fix-rev"]}">fix</a>'
    return f'''<p>The same chip RTL as the layout runs on a Basys 3 FPGA board at 50 MHz. {t("board-bringup", "The host reads the chip ID (0x5045) and the clock (50.000 MHz), and every on-chip self-test passes: UART loopback, record and replay (24 edges, every interval exact), USB loopback and Ethernet loopback.")} {run("fpga-run", "Bitstream build")}</p>
<p>Timing was measured with a XIAO RP2040 whose PIO samples the pins every 5 ns. It is a sampled edge timer: it reports whole samples of a logic level, not voltages or rise times. {probe}</p>
<p id="lab-devices"><b>A lab scope, 10 December.</b> We tested the board in a university lab with a Rohde &amp; Schwarz RTB2004 oscilloscope and four real devices. An SGTL5000 audio codec and an RP2040’s I²C block answered over I²C, and an lwIP network stack answered 10 of 10 pings over 10 Mbit/s Ethernet frames. This is an FPGA, not silicon, and the scope numbers come from single captures and screenshots, not statistics. <a href="writeup.html#a-scope-and-real-devices-10-december">The session in the write-up</a> · <a href="{REPO}/blob/main/docs/verification.md#lab-session-10-december-every-result">Every result with its weak point</a> · <a href="{REPO}/tree/main/test/board/2026-12-10-lab">Data and logs</a></p>
<p id="lab-14-dec"><b>Real devices and blind transmitters, 14 December.</b> A second lab session declared each run before it ran and published every FAIL, harness fault and rerun. The blind transmitters ran on the board again with both judges: {t("round7c")} passed in Round 7c, the result of record, and {t("round7d")} in Round 7d, a partial rerun that ran {t("round7d-ran")}. <a href="bench.html">The test matrix</a> · <a href="{REPO}/blob/{REV}/docs/lab-2026-12-14.md">Lab record</a> · <a href="results.html#round-7">Rounds 7c and 7d</a></p>
<p><b>A Mac as the USB host, 10 December.</b> That evening the board ran the shipped keyboard program on a Mac’s USB port. The Mac enumerated it at low speed, listed it as a keyboard and took every key report of the 530 characters it typed. One engine did the wire protocol and every timed answer. Python on the same Mac chose the descriptors and the key codes. Two runs, one Mac. <a href="writeup.html#usb-keyboard">Picture and clip</a> · <a href="{REPO}/blob/main/test/board/2026-12-10-usb-keyboard-mac-session/README.md">Records</a></p>
{scope_figure("grid")}
{scope_figure("zoom")}
<p><b>Reflex.</b> Predicted: a band one clock (20 ns) wide whatever the host does. Measured: {t("reflex-none", w(b["none"]))} with no traffic, {t("reflex-hammer", w(b["hammer"]))} under heavy host traffic. Each width is fitted to 5,000 or more edges. While the host rewrote program memory, 8 of 20,000 edges came one clock later, as the proof allows. This test measures the delay from an input to its answer, not whether data moves an edge. On the lab scope the band was 20.8 ns wide in all three traffic cases, read from screenshots (about ±2 ns, no event count). <a href="writeup.html#measured-on-an-fpga-board">Charts and method</a></p>
{scope_figure("reflex")}
<p><b>Bridge.</b> {t("bridge-board")} DMX frames produced a WS2812 edge. The fitted spread was {t("bridge-width", w(b["bridge"]))} against a prediction of 120 ns. The predicted start was one clock late. This probe measured timing only. <a href="figures/board-bridge.svg">Bridge chart</a></p>
<div class="tw"><table class="stack"><thead><tr><th>Test on the board</th><th>Result</th></tr></thead><tbody>
<tr><td data-label="Test">Bit-error test through the on-chip loopback, PRBS-7 and PRBS-15 at 142 kbit/s</td><td data-label="Result">{t("board-bert", "131 million bits, 0 errors")}</td></tr>
<tr><td data-label="Test">Two overnight soaks, 9-10 and 11 December: three engines in lockstep with the model, and a bit-error test through the on-chip loopback</td><td data-label="Result">{t("soak-ticks")} and {t("soak2-ticks")} lockstep ticks, {t("soak2-mismatches")} mismatches. {t("soak-bert-bits")} and {t("soak2-bert-bits")} bits, {t("soak2-bert-errors")} errors. Lost USB replies: {t("soak-reruns")}, then {t("soak2-reruns")}. {source("docs/board-soak.md", "First")} · {source("docs/board-soak-2026-12-11.md", "Second")}</td></tr>
<tr><td data-label="Test">Glitch test: the UART receiver hit with glitches, compared with the prediction from its program</td><td data-label="Result">{t("board-xray", "0 of 20,153 cells differ")}</td></tr>
<tr><td data-label="Test">Ten captures of 7 protocols on the probe, decoded by <code>sigrok-cli</code> (UART ×3, WS2812, CAN ×2, DMX and NEC replayed, 1-Wire and DALI push-pull copies)</td><td data-label="Result">{t("board-captures", "Same decode as the project’s own copy of each decoder. 1,615 of 1,616 edges within one sample of the model. The first WS2812 capture missed the datasheet windows, and the firmware was retimed. The recapture is inside them, but its 1-bit low time is under the WS2812B V5 minimum. The shipped 600 ns program’s waveform was timed on the board on 14 December, inside the V5 windows, with no LED attached.")} <a href="{REPO}/tree/main/test/board/2026-12-09-capture-ws2812">Recapture</a> · <a href="{REPO}/tree/main/test/board/2026-12-14-lab/swap3">Live-reload run</a> · {run("board-capture-run", "sigrok run")}</td></tr>
<tr><td data-label="Test">Sound-card mode: a full song played from the board, recorded on the probe</td><td data-label="Result">{t("board-dac", "0.98 correlation with the stream sent")}</td></tr>
</tbody></table></div>
<p>Each board run keeps its raw captures and its verdict. Of the {t("witness-folders")} runs on 9–10 December, {t("witness-recorded-fail")} record a FAIL, and all are published: the WS2812 capture above; an earlier run that failed on a host-tool bug since fixed; a set of controls broken on purpose, which showed that the edge-against-model check misses a clock-divider error that the datasheet windows catch ({source("test/board/2026-12-09-controls-broken/README.md", "controls")}); and the XIAO-to-Chronium UART run with stray bytes at 1,562,500 Bd ({source("test/board/2026-12-09-xiao-uart-hw-reverse/README.md", "reverse")}). {source("test/board/README.md", "Board runs")}</p>
<p>On 11 December, an RP2040 running Raspberry Pi’s debugprobe firmware sent UART data to the FPGA. The {source("test/board/2026-12-11-uart-debugprobe.ANALYSIS.md", "first run failed")}. In the paced rerun, {source("test/board/2026-12-11-uart-debugprobe-paced-57870/README.md", "57,870 Bd passed")} and {source("test/board/2026-12-11-uart-debugprobe-paced-115741/README.md", "115,741 Bd failed")} when the host link dropped. The original high-speed failure remains unexplained.</p>
<p>{t("board-finding", "The board found three bugs in the host tool and one firmware timing fault (WS2812), all fixed, with no confirmed chip fault.")} <a href="{REPO}/commit/3da348f2">Glitch-test fix</a> · {fix.replace(">fix<", ">Exit fix<")} · <a href="{REPO}/tree/4777d9f1/docs/board-capture-2026-12-09">Captures</a></p>'''


def guarantee_split():
    """Which shipped programs carry the timing guarantee, straight from docs/timing-table.md (the timing tool's own table):
    the programs it does not flag, the ones it flags, and what the nine named protocols get."""
    table = (FIGS.parent / "timing-table.md").read_text()
    rows = re.findall(r"^\| \[(\w+)\s*\]\([^)]*\) \|[^|]*\|[^|]*\|[^|]*\| ([^|]*?) \|", table, flags=re.M)
    carry = sorted({n for n, v in rows if v == "no"})
    flagged = sorted({n for n, v in rows if v.startswith("yes")})
    assert carry == sorted(QUALIFYING) and len(carry) == int(N["timing-fixed"]) and len(flagged) == int(N["timing-flagged"]), (len(carry), len(flagged))
    code = lambda names: ", ".join(f"<code>{n}</code>" for n in names)
    # The nine protocols the competition names: every shipped program for each that drives pins, by the tool's verdict.
    named = [("UART", ["uart_tx", "uart_tx_min"]), ("SPI", ["spi_master", "spi_fast", "spi_device", "qspi_read"]), ("I²C", ["i2c_master", "i2c_stream"]),
             ("USB", ["usb_ls_tx", "usb_ls_dev", "usb_ls_hid"]), ("Ethernet", ["eth_tx", "eth_tx_fcs"]), ("CAN", ["can_tx", "can_rx", "can_rx_line"]),
             ("JTAG", ["jtag"]), ("SWD", ["swd"]), ("PS/2", ["ps2_host"])]
    def row(name, progs):
        assert all(p in carry or p in flagged for p in progs), progs
        yes, no = [p for p in progs if p in carry], [p for p in progs if p in flagged]
        return (f'<tr><th scope="row">{name}</th><td data-label="Carries the guarantee">{code(yes) or "none"}</td>'
                f'<td data-label="Flagged: data can move an edge">{code(no) or "none"}</td></tr>')
    return (f'<p>{escape(CLAIM_ONE)} {escape(CLAIM_SCOPE)} {escape(CLAIM_HOST)} The split below is the timing tool’s own. The tool is tested, not proved. '
            f'{source("docs/timing-table.md", "The table, with the reason for each flag")}</p>'
            '<div class="tw"><table class="stack"><thead><tr><th scope="col">Named protocol</th><th scope="col">Carries the guarantee</th>'
            '<th scope="col">Flagged: data can move an edge</th></tr></thead><tbody>' + "".join(row(*r) for r in named) + '</tbody></table></div>'
            f'<p>Receive-only programs drive no pin and are not in this count. CAN and USB insert stuffing bits, so their length follows the data. '
            f'An Ethernet frame can be any length.</p>'
            f'<details><summary>All {len(carry)} programs that carry the guarantee, and the {len(flagged)} that are flagged</summary>'
            f'<p><b>Carry it ({len(carry)}):</b> {code(carry)}.</p><p><b>Flagged ({len(flagged)}):</b> {code(flagged)}.</p></details>')


def the_chip():
    """The chip at a glance (moved here from the write-up's opening, judge panel round 2)."""
    rows = [("Process and size", f"IHP 130 nm (SG13CMOS5L), Tiny Tapeout {t('tile')}"),
            ("Inside", "3 programmable engines, 16-bit instructions, 512 words of program memory each"),
            ("Clock", f"{t('run-clock')} guaranteed, and the firmware assumes it. Worst setup slack {t('sdc-50-worst')}. <a href=\"#limits\">Faster clocks</a>"),
            ("Status", "layout passes Tiny Tapeout's flow checks; the same RTL runs on a Basys 3 FPGA board")]
    return ('<div class="tw"><table class="stack"><tbody>' + "".join(f'<tr><th scope="row">{a}</th><td data-label="{a}">{b}</td></tr>' for a, b in rows)
            + '</tbody></table></div>')


def evidence_page(render=None):
    """Verification and Results in one page (site review, 15 Dec): the five-step ladder, the blind tests (Round 5 and Round 8
    first, earlier rounds in one short table), what each check shows and does not cover, and the limits. Everything else is
    docs/verification.md on GitHub. Every id the old verification.html and results.html carried is kept here, so their
    redirects (build_site.RETIRED) can pass the hash through."""
    hook = scrolly("ladder", '<figure class="hook"><img src="figures/wu-ladder.svg" width="800" height="200" alt="Five steps left to right: model, RTL, '
                   'gates, layout and board, each checked against the one before">'
                   '</figure>' + phone_flow(LADDER, "ladder"))
    hook += '<p class="judges-link"><a href="writeup.html#check-it-yourself">Try the six checks</a></p>'
    old_results = "".join(f'<span id="{a}"></span>' for a in ("how-it-works", "how-the-draw-worked", "rounds", "verdicts", "why-two-fail"))
    board = (f'<p><span id="on-the-board"></span><span id="lab-devices"></span><span id="lab-14-dec"></span><span id="the-chip"></span>'
             f'On a Basys 3 FPGA board, Chronium exchanged data with real devices in all nine competition protocols; '
             f'every test was declared before it ran and every run is published, failures included. '
             f'<a href="bench.html">The real-device record</a> · <a href="writeup.html#measured-on-an-fpga-board">Board measurements in the write-up</a> · '
             + source("docs/verification.md#lab-session-10-december-every-result", "Lab session of 10 December") + '</p>')
    guarantee = (f'<p><span id="guarantee"></span>The timing guarantee covers {t("timing-fixed")} of the {t("timing-writers")} shipped programs that drive pins. '
                 f'The timing tool flags the other {t("timing-flagged")}. {source("docs/timing-table.md", "Which programs, and why")} · '
                 + source("docs/verification.md", "Full verification records") + '</p>')
    return doc("Evidence", "What was tested, what each check shows, and what it does not cover.", hook,
               [("blind-tests", "Blind tests"), ("evidence", "What each check shows"), ("limits", "Limits")],
               chapter("blind-tests", "Blind tests", old_results + blind_tests())
               + chapter("evidence", "What each check shows", '<span id="timing-proof"></span>' + guarantee + evidence_table() + board)
               + chapter("limits", "Limits", verification_limits()), next_page("demos.html", "demos"))


# ---------------------------------------------------------------- results

def rev_source(rev_key, path, label):
    """A source link pinned to a branch commit that is not yet on the lock (marked in sitenums)."""
    return f'<a href="{REPO}/blob/{N[rev_key]}/{path}">{escape(label)}</a>'


# The 3D layer view in the write-up's "Hardware and area" (owner, 11 Dec: in place of the static layer figure, which stays
# its still, its fallback and the PDF's picture). Default look normal (owner, 11 Dec: the pixel look hides detail), with a
# Look control (Normal, Pixel) and a Reset view button. Data: docs/media/chip3d/
# from tools/chip3d_prep.py (the signed-off GDS). Script: chip3d.js with vendor/three-chip.min.js.
# Every card states only what its linked page states. The card wording awaits the owner's read before any push.
CHIP3D = "media/chip3d/"
CHIP3D_LOOK = "normal"          # "pixel" or "normal"; the buttons switch live and ?chip=pixel picks the other on load
# The live view's layer colours (owner, 12 Dec: "hard to actually see the layers"): every pair of neighbouring sheets differs
# in hue as well as lightness: violet, coral, white posts, lavender, magenta, orange, cream. The still keeps the render's own
# key (LAYERS below). chip3d.js reads these over the colours in chip3d.json, so the hashed data files do not change.
CHIP3D_COLOURS = {"NWell": "#3A3150", "Activ": "#7B6BFF", "GatPoly": "#FF5E7E", "Cont": "#F2EEF8", "Metal1": "#B79BFF",
                  "Via1": "#F2EEF8", "Metal2": "#FF5FCF", "Via2": "#F2EEF8", "Metal3": "#FF8A3D", "Via3": "#F2EEF8",
                  "Metal4": "#FFDDA0"}
# The pixel look's palette: the page background and card, one guide grey, the well, the layer colours, a dark and a light
# tone for the lit metal, and the outline white.
CHIP3D_PALETTE = ("#100D12 #1C1920 #4A4452 #3A3150 #2A2346 #7B6BFF #FF5E7E #F2EEF8 #B79BFF #6E4FB0 #FF5FCF #9C2F7E "
                  "#FF8A3D #A8521F #FFDDA0 #FFF6E6 #FFFFFF")
# (pick, button label, swatch colour or None, card heading, what it is, card key)
CHIP3D_PICKS = [
    ("active", "Active", CHIP3D_COLOURS["Activ"], "Active", "The silicon areas where the transistors are made.", "cells"),
    ("poly", "Polysilicon", CHIP3D_COLOURS["GatPoly"], "Polysilicon", "The transistor gates.", "cells"),
    ("contacts", "Contacts and vias", CHIP3D_COLOURS["Cont"], "Contacts and vias", "Posts that join each layer to the one above.", "cells"),
    ("m1", "Metal1", CHIP3D_COLOURS["Metal1"], "Metal1", "The first metal layer, closest to the transistors.", "wires"),
    ("m2", "Metal2", CHIP3D_COLOURS["Metal2"], "Metal2", "The second metal layer, for signal wiring.", "wires"),
    ("m3", "Metal3", CHIP3D_COLOURS["Metal3"], "Metal3", "The third metal layer, for signal wiring.", "wires"),
    ("m4", "Metal4", CHIP3D_COLOURS["Metal4"], "Metal4", "The top layer this design draws. Its straps carry power. The layers above belong to Tiny Tapeout’s shared chip.", "pins"),
    ("engines", "Engines", None, "Engines", "Three identical engines. Each runs its own program on its own pins. The outlines are approximate: squares where one engine owns 40% of the cell area.", "engines"),
    ("memories", "Memories", None, "Memories", "Four SRAM blocks along the front edge.", "memories"),
    ("pins", "Pins", None, "Pins", "All 43 signal pins enter along the back edge.", "pins"),
]
CHIP3D_FACTS = {
    "cells": ("The signed-off layout was read back from its shapes. A solver proved it equal to the design.",
              "verification.html#evidence", "How the layout was checked"),
    "wires": (f"At {N['run-clock']}, every setup check passes under our own timing constraints. The worst setup slack is {N['sdc-50-worst']}.",
              "#what-is-claimed-and-how-it-is-checked", "What is claimed, and how it is checked"),
    "pins": (f"A solver proves that data cannot move a pin change to another clock tick. It covers all {N['pad-outputs']} protocol outputs. "
             "It holds for programs whose branches and waits ignore the data.", "verification.html#timing-proof", "The proof"),
    "engines": (f"The RTL equals the Python model on every clock, over {N['long-clocks']} random clocks.",
                "verification.html#evidence", "What each check shows"),
    "memories": ("Each engine reads its program from its own SRAM of 512 words × 16 bits. The taller block is the packet RAM, 1,024 words × 16 bits.",
                 "tour.html", "Layout tour"),
}
CHIP3D_HONEST = "The live view is the whole v5-final layout, drawn from its GDS, with heights stretched about 20 times."


def chip_figure(img, caption):
    """The write-up's layer figure as the 3D view: the render stays as the still (first paint, reduced motion, no WebGL2,
    print), the canvas fades in over it once chip3d.js has loaded. chip3d.js itself loads only when the figure comes near
    the screen, so the page's first load does not grow."""
    def button(pick, label, colour, attr="data-pick"):
        sw = f'<i style="background:{colour}"></i>' if colour else ''
        return f'<button type="button" {attr}="{pick}" aria-pressed="false">{sw}{escape(label)}</button>'
    cards = "".join(
        f'<div class="chip3d-card" data-card="{pick}" hidden><h3>{escape(head)}</h3><p>{escape(what)}</p>'
        f'<p>{escape(CHIP3D_FACTS[key][0])}</p><p><a href="{CHIP3D_FACTS[key][1]}">{escape(CHIP3D_FACTS[key][2])}</a></p></div>'
        for pick, _, _, head, what, key in CHIP3D_PICKS)
    layers = "".join(button(p, l, c) for p, l, c, *_ in CHIP3D_PICKS if c)
    regions = "".join(button(p, l, c) for p, l, c, *_ in CHIP3D_PICKS if not c)
    looks = button("normal", "Normal", None, "data-look-pick") + button("pixel", "Pixel", None, "data-look-pick")
    alt = re.search(r'alt="([^"]*)"', img).group(1)
    colours = " ".join(f"{k}:{v}" for k, v in CHIP3D_COLOURS.items())
    still = re.sub(r'<img ', '<img class="chip3d-still" loading="lazy" decoding="async" ', img, count=1)
    loader = ('<script>(function(){var f=document.getElementById("chip3d"),go=function(){var s=document.createElement("script");'
              's.src="chip3d.js";document.head.appendChild(s)};if(!("IntersectionObserver"in window))return go();'
              'var o=new IntersectionObserver(function(e){if(e.some(function(x){return x.isIntersecting})){o.disconnect();go()}},'
              '{rootMargin:"600px"});o.observe(f)})()</script>')
    return (f'<figure class="chip3d wu-chip3d" id="chip3d" data-look="{CHIP3D_LOOK}" data-src="{CHIP3D}" data-three="vendor/three-chip.min.js" '
            f'data-palette="{CHIP3D_PALETTE}" data-colours="{colours}" data-canvas-label="Chronium’s whole layout, drawn from its GDS file, layers lifted apart. Drag or use the arrow keys to turn it.">'
            f'<div class="chip3d-stage">{still}</div>'
            '<div class="chip3d-ui"><label class="chip3d-lift"><span>Lift the layers</span><input type="range" min="0" max="100" value="70"></label>'
            f'<div class="chip3d-picks" role="group" aria-label="Layers">{layers}</div>'
            f'<div class="chip3d-picks chip3d-regions" role="group" aria-label="Regions">{regions}</div>'
            '<div class="chip3d-bar"><div class="chip3d-looks"><span class="chip3d-looks-label" id="chip3d-look-label">Look</span>'
            f'<div class="chip3d-seg" role="group" aria-labelledby="chip3d-look-label">{looks}</div></div>'
            '<button type="button" class="chip3d-reset">Reset view</button></div></div>'
            f'<div class="chip3d-cards" aria-live="polite"><p class="chip3d-hint">Drag to turn it. Pick a layer or a region.</p>{cards}</div>'
            f'<figcaption><p>{caption} <span class="screen-only">{escape(CHIP3D_HONEST)}</span></p></figcaption></figure>{loader}')


# The layer render's colours (the render's own palette; private/drafts/demo-video/exploded/notes.md, "vapor" column).
LAYERS = [("Active", "#6A5AE0"), ("Polysilicon", "#FF8095"), ("Contacts and vias", "#E9E7EC"), ("Metal1", "#C9A0FF"),
          ("Metal2", "#FF7AC8"), ("Metal3", "#FF8A5A"), ("Metal4", "#FFAA55")]
LAYER_KEY = ('<ul class="vf-key" aria-label="Layer colours, bottom to top">'
             + "".join(f'<li><i style="background:{c}"></i>{name}</li>' for name, c in LAYERS) + '</ul>')


def nine_cards():
    """The write-up's nine-protocol tiles on the site, as cards like Every round: one pixel square per 14 Dec run of
    record, in order, each opening its witness. The markdown (and PDF) keep figures/wu-nine-real.svg, drawn from the same data."""
    from bench import SHORT, build, nine_protocols, pixel_mark, run_link
    rows, runs, _ = build()
    tiles = nine_protocols(rows)
    assert sum(len(r["runs"]) for t in tiles for r in t["rows"]) == len(runs), "every run of record belongs to one protocol"
    word = {"pass": "Pass", "fail": "FAIL", "fault": "Test rig fault"}
    mark = lambda kind: f'<svg aria-hidden="true" width="14" height="14" viewBox="0 0 14 14" shape-rendering="crispEdges">{pixel_mark(kind)}</svg>'
    sq = lambda kind: f'<span class="psq {kind}">{mark(kind)}</span>'
    cards = []
    for tl in tiles:
        marks = []
        for r in tl["rows"]:
            for run in r["runs"]:
                href, label = run_link(run)
                marks.append(f'<a class="psq {run["kind"]}" href="{escape(href)}" title="{escape(label)}" aria-label="{escape(label)}">{mark(run["kind"])}</a>')
        foot = (f'<span class="psqs">{"".join(marks)}</span>' if marks else '<span class="rc-badge">10 Dec bench</span>')
        anchor = re.sub(r"[^a-z0-9]+", "", tl["name"].lower())
        cards.append(f'<li><span class="lab">{escape(tl["peer"])}</span><b class="big">{escape(tl["name"])}</b>'
                     f'<p>{escape(SHORT[tl["name"]].replace(" (10 Dec)", ""))}</p><p class="rc-foot">{foot}<a href="bench.html#p-{anchor}">Record</a></p></li>')
    key = " ".join(f'<span class="psk">{sq(k)}{w}</span>' for k, w in word.items())
    real = sum(tl["real"] for tl in tiles)
    return (f'<div class="nine-cards"><p class="nine-head pix">{real} of {len(tiles)} protocols met a real device</p><p class="grid-note">{escape(BRIEF_PS2)}</p>'
            f'<ol class="rounds nine">{"".join(cards)}</ol>'
            f'<p class="rounds-sum nine-key">{key}<span>One square per 14 Dec run of record, in order.</span></p></div>')


def blind_tests():
    """Round 5 and Round 8 lead; Rounds 1 to 4 and the board replays before Round 8 sit in one short table. Their full
    record is stranger/README.md and docs/verification.md."""
    lab = f"{REPO}/blob/{REV}/docs/lab-2026-12-14.md"
    r5 = (f'<p>In <a href="{REPO}/blob/{REV}/stranger/ROUND5-RESULTS.md">Round 5</a>, fresh AI agents wrote a transmitter for each of sigrok’s 68 logic decoders. '
          f'Each had a protocol, the manual and the programming tools, but no example programs and no decoder code. A public random draw set the test '
          f'messages after the programs were handed in. {t("round5")} passed every judge (the model, sigrok-cli and the RTL) with no host help. '
          f'I had predicted {t("round5-predicted")}.</p>'
          '<figure class="sum-fig"><img src="figures/wu-round5-68.svg" width="800" height="528" loading="lazy" decoding="async" '
          'alt="A grid of 68 squares, one per sigrok logic decoder. 65 pass every judge. spi and wiegand, outlined in orange with a cross, passed on the model '
          'but failed on the RTL. avr_pdi, outlined in cyan with a plus, needed host help."></figure>'
          '<p class="grid-note">spi and wiegand failed on the chip design because their test set-up left one reset pin unset. The failing spi is a blind '
          'agent’s program, not the shipped SPI program. avr_pdi needed the host’s help, so it is not counted.</p>')
    rows = [(f"{REPO}/blob/{REV}/stranger/ROUND5-RESULTS.md", "Round 5", "Transmitters for all 68 sigrok decoders", t("round5"), t("round5-predicted")),
            (f"{REPO}/blob/{REV}/stranger/RECEIVE-RESULTS.md", "Receive test", f"Receivers for {t('receive-drawn')} randomly chosen decoders",
             f'{t("receive-pass")} of {t("receive-drawn")}', t("receive-predicted")),
            (f"{REPO}/blob/{REV}/stranger/XVENDOR-RESULTS.md", "GPT, a different AI family", "Receivers for 30 decoders", t("xvendor-b"), t("xvendor-b-predicted")),
            (f"{REPO}/blob/{REV}/stranger/INVENTED-RESULTS.md", "Invented protocols", "Programs for protocols invented for the test",
             f'Claude {t("invented-claude")}, GPT {t("invented-gpt")}', f'{t("invented-claude-predicted")} and {t("invented-gpt-predicted")}')]
    heads = ["Blind test", "What the agents wrote", "Passed", "Predicted"]
    table = ('<div class="tw"><table class="stack"><thead><tr>' + "".join(f'<th scope="col">{h}</th>' for h in heads) + '</tr></thead><tbody>'
             + "".join(f'<tr><th scope="row"><a href="{u}">{n}</a></th>' + labelled([w, p, q], heads[1:]) + '</tr>' for u, n, w, p, q in rows)
             + '</tbody></table></div>')
    r8 = (f'<p><span id="round-6"></span><span id="round-7"></span><b>On the board.</b> <a href="{REPO}/blob/{REV}/stranger/ROUND6B-RESULTS.md">Round 8</a> '
          f'(recorded as Round 6B) replayed 37 earlier blind transmitters on the Basys 3, with the chip’s packet RAM and DMA feeding the data. '
          f'{t("round8")} decoded, by both judges; I had predicted {t("round8-predicted")}. When the host fed each word over USB instead, the same 37 gave '
          f'{t("round6")} in Round 6 (one judge), {t("round7c")} in <a href="{lab}#round-7c">Round 7c</a> and {t("round7d")} in the partial rerun, '
          f'<a href="{lab}#round-7d">Round 7d</a>. Those programs came from the earlier rounds, whose agents could read the decoder code.</p>')
    earlier = [("Tests 1 and 2", f"9 of 10 and {t('draw2-model')}", source("stranger/README.md", "Record")),
               ("The sweep", t("sweep-strict"), source("stranger/SWEEP-RESULTS.md", "Record")),
               ('<span id="round-3"></span>Round 3: protocols the chip ships, its programs withheld', t("round3"), rev_source("round3-rev", "stranger/ROUND3-RESULTS.md", "Record")),
               ('<span id="round-4"></span>Round 4: second attempts by fresh agents', t("round4"), source("stranger/ROUND4-RESULTS.md", "Record")),
               ('<span id="draws-on-the-chip"></span>The same attempts on the RTL over SPI', "All but FlexRay, LFAST and dcf77 decode",
                source("stranger/RTL-SPI-ALL.md", "Rules") + " · " + run("rtl-all68-run", "Run"))]
    eh = ["Round", "Result", "Record"]
    etable = ('<div class="tw"><table class="stack"><thead><tr>' + "".join(f'<th scope="col">{h}</th>' for h in eh) + '</tr></thead><tbody>'
              + "".join(f'<tr><th scope="row">{n}</th>' + labelled([r, l], eh[1:]) + '</tr>' for n, r, l in earlier) + '</tbody></table></div>')
    early = (f'<h3 id="earlier-rounds">Earlier rounds</h3><p>Before Round 5, agents could read the decoder code and run the judge, and a second '
             f'attempt by a fresh agent was allowed. These rounds ran on the Python model. Their summed count is in '
             + source("docs/verification.md#blind-tests-rounds-and-counts", "the verification records") + '.</p>' + etable
             + '<p class="grid-note"><span id="maple-bus"></span>The Maple Bus transmitter, which turned the checksum unit into an XOR, is in '
               '<a href="writeup.html#can-it-learn-a-new-protocol">the write-up</a>.</p>')
    return r5 + '<p>The table compares each blind test with the prediction published before it ran.</p>' + table + r8 + early


# ---------------------------------------------------------------- demos

def quadrant(anchor, name, line, visual, more, href):
    return (f'<article class="quad" id="{anchor}"><header><h2>{name}</h2><a class="more" href="{href}">{more}</a></header>'
            f'<p>{line}</p><div class="vis">{visual}</div></article>')


def demos_page():
    """One screen: the chip's video, the audio recording from the board, and the band's piano roll on the full second row.
    Owner's site review (10 Dec): the bridge chart is gone from this page (it read as two unrelated boxes; the result is
    on Verification), and the audio demo shows the real recording."""
    video = ('<video class="fill" data-autoloop data-toggle data-frames="60" muted loop playsinline preload="metadata" width="640" height="480" '
             'poster="media/video/title-poster.png" aria-label="Chip video: CHRONIUM over a striped sun, palms either side of a road, a car" '
             'src="media/video/title.mp4"></video>')
    clip = "media/board/audio-shield-speaker"
    shield = (f'<div class="media shield-clip"><video controls playsinline preload="none" width="540" height="720" poster="{clip}-poster.jpg" '
              f'aria-label="recording of the FPGA board playing a melody through a codec and a small speaker" src="{clip}.mp4"></video></div>')
    audio = ('<div class="listen-mini"><audio id="demo-band" controls preload="metadata" aria-label="Smooth Grooves" '
             'src="media/audio/smooth-grooves-band.mp3"></audio><div data-band="smooth-grooves" data-audio="demo-band" data-compact></div></div>')
    grid = ('<div class="quads three">'
            + quadrant("video", "Video", "640 × 480 VGA from three engines. The chip has no video hardware; the same scene runs on a "
                       f"Basys 3 FPGA board. {source('sw/programs/vga_sync.pasm', 'vga_sync.pasm')}",
                       video, "On the board", "media/board/basys3-vga-clip.mp4")
            + quadrant("audio-board", "Live on the FPGA", "The board plays the tune below through a speaker. Chronium configures the SGTL5000 audio codec over I²C.",
                       shield, "Codec test", "bench.html#p-ic")
            + quadrant("audio", "Audio", "Three engines play a band on ten pins, in simulation. Tap the roll to jump.", audio, "How the band plays", "#smooth-grooves-band")
            + '</div>')
    lab = "test/board/2026-12-10-lab"
    def clip(name, w, h, label, sound):
        """A lab clip: nothing loads until it is played (sound) or scrolled into view (silent loop)."""
        if sound:
            return (f'<div class="media"><video controls playsinline preload="none" width="{w}" height="{h}" poster="media/board/{name}-poster.jpg" '
                    f'aria-label="{label}" src="media/board/{name}.mp4"></video></div>')
        return (f'<video data-autoloop data-toggle muted loop playsinline preload="none" width="{w}" height="{h}" poster="media/board/{name}-poster.jpg" '
                f'aria-label="{label}" src="media/board/{name}.mp4"></video>')
    big = lambda words, unit: f'<div class="lab-num"><b>{words}</b><span>{unit}</span></div>'
    # (title, visual, caption of at most 20 words, evidence link). Every claim is a row of Verification's lab table.
    cards = [("MIDI keyboard", clip("midi-synth", 640, 360, "recording of a MIDI keyboard playing notes that the FPGA board sounds", True),
              "A Mac reads the keys and writes Chronium’s registers. Chronium makes every audio sample.",
              source(f"{lab}/synth/readings.txt", "Logs")),
             ("USB keyboard", clip("usb-keyboard-card", 640, 360, "recording of the FPGA board typing into a Mac text editor as a USB keyboard", False),
              "Chronium types into a Mac’s text editor as a low-speed USB keyboard. Python on the Mac supplied the key codes.",
              source("test/board/2026-12-10-usb-keyboard-mac-session/README.md", "Records")),
             ("UART on the scope", clip("scope-grid-clip", 640, 360, "recording of an oscilloscope screen: a UART’s edges pile up on evenly spaced lines", False),
              "UART has no clock wire, so each side keeps its own time. Every edge lands on the 8.64 µs grid.",
              source("docs/verification.md#lab-session-10-december-every-result", "Method: infinite persistence, one session")),
             ("Ethernet ping", big("10 of 10", "pings answered"),
              "lwIP on a XIAO RP2040 answered. Two 3.3 V logic wires, so not 10BASE-T electrically.",
              source(f"{lab}/eth/eth-pico-bench/tshark.txt", "Capture")),
             ("I²C, clock held", big("16 + 16", "bytes matched"),
              "A XIAO RP2040 target held the clock up to 1,000 µs. Random bytes matched in both directions.",
              source(f"{lab}/i2c/witness/README.md", "Record"))]
    for _, _, say, _ in cards:
        assert len(say.split()) <= 20, say
    more = ('<section class="lab-cards" id="lab"><h2>From the lab, 10 December</h2>'
            '<p class="lab-lead">The Basys 3 FPGA connected to real devices and an oscilloscope.</p><div class="lab-grid">'
            + "".join(f'<article class="lab-card"><div class="lab-vis">{vis}</div><h3>{name}</h3><p>{say} {link}</p></article>'
                      for name, vis, say, link in cards) + '</div></section>')
    grid += more
    return ('<div class="demos-head"><h1 class="phone-title">Demos</h1><p>Video, audio and real devices, all from programs on three engines.</p></div>'
            + grid + band_section() + '<p class="tour-line">Explore the signed-off layout layer by layer: <a href="tour.html">take the layout tour →</a></p>'
            + '<span id="bridge"></span><span id="maple"></span><span id="on-the-board"></span>' + next_page("playground/index.html", "playground"))


def band_section():
    """The former Audio page (listen.html, folded in 15 Dec): the full piano roll and how the band plays."""
    from build_site import render_md
    text = (DOCS / "listen.md").read_text().split("\n", 1)[1]          # drop its "# Audio demo" title
    text = re.sub(r"<script[^>]*>.*?</script>\s*", "", text, flags=re.S)      # demos.html loads the band scripts once
    text = re.sub(r'<div class="listen".*?</div>\s*</div>\s*', "", text, flags=re.S)  # the player above is the same recording
    text = text.replace("## How the band plays", '<span id="how-the-band-plays"></span>\n\n### How the band plays')
    return ('<section class="band-full" id="smooth-grooves-band"><span id="smooth-grooves"></span><span id="sg-band"></span><h2>The band</h2>'
            f'{render_md(text)}</section>')


# ---------------------------------------------------------------- for judges

POST = "https://blog.janestreet.com/protocol-emulator-asic-competition/"


def judges_page(text=None, render=None):
    """docs/judges.md (the submission summary; the URL stays judges.html), whole, in document order, so the site page and
    the markdown cannot drift: the title, the opening paragraph as the lead, the other paragraphs above the first '## '
    heading, then one chapter per '## ' heading. Tables become labelled cards on phones. render:
    build_site.judges_render (links to site pages where they exist, to GitHub otherwise)."""
    if text is None:
        text = (DOCS / "judges.md").read_text()
    if render is None:
        from build_site import judges_render as render
    parts = re.split(r"^## (.+)$", text, flags=re.M)
    assert len(parts) > 1, "docs/judges.md: '## ' sections follow the opening"
    heading, lead, intro = re.fullmatch(r"# (.+?)\n+(.+?)(?:\n\n(.*))?\s*", parts[0], flags=re.S).groups()
    assert "\n\n" not in lead, "docs/judges.md: the first paragraph under the title is the lead"
    lead = re.fullmatch(r"<p>(.*)</p>", render(lead).strip(), flags=re.S)[1]
    body = render(intro) if intro else ""
    for name, contents in zip(parts[1::2], parts[2::2], strict=True):
        markup = re.sub(r"<table>.*?</table>", lambda m: stack_table(m[0]), render(contents), flags=re.S)
        body += chapter(re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-"), escape(name), markup)
    # Site colours: the timing figure in its dark drawing (as on the write-up page). Each picture paragraph becomes a
    # centred figure; an italic line right under the picture is its caption; two pictures side by side are a pair.
    body = body.replace("figures/wu-claim.svg", "figures/wu-claim-dark.svg")

    def figure(m):
        pics, cap = re.findall(r"<img [^>]*>", m[1]), m[2]
        kind = "sum-fig sum-pair" if len(pics) > 1 else "sum-fig"
        caption = f"<figcaption>{cap}</figcaption>" if cap else ""
        return f'<figure class="{kind}">{"".join(pics)}{caption}</figure>'
    body = re.sub(r"<p>((?:\s*<img [^>]*>)+)\s*(?:<em>((?:(?!</p>).)*?)</em>)?\s*</p>", figure, body, flags=re.S)
    body = phone_picture(body)   # the block diagram's phone drawing below 820 px (site review, 15 Dec)
    return doc(escape(heading), lead, "", [], f'<article class="judges">{body}</article>',
               next_page("writeup.html", "the write-up"))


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
    # Keep the problem, idea and results together. The first figure becomes the interactive comparison.
    paras = [x for x in re.split(r"\n\s*\n", parts[0].strip()) if x.strip()]
    is_figure = lambda x: x.startswith("![") or bool(re.match(r"\*(?!\*)", x))
    first_fig = next((i for i, x in enumerate(paras) if is_figure(x)), len(paras))
    statement = paras[:first_fig]
    parts[0] = "\n\n".join(paras[first_fig:])
    if parts[0].strip():
        sections.append(f'<div class="writeup-intro body">{render(parts[0])}</div>')
    for heading, md in zip(parts[1::2], parts[2::2]):
        anchor = re.sub(r"[^a-z0-9]+", "-", heading.lower()).strip("-")
        contents.append((anchor, inline(heading)))
        sections.append(chapter(anchor, inline(heading), render(md)))
    markup = "".join(sections)
    # The five checks (formerly judges.html) stack as cards on phones.
    markup = re.sub(r'(id="check-it-yourself".*?)(<table>.*?</table>)', lambda m: m.group(1) + stack_table(m.group(2)), markup, count=1, flags=re.S)
    # So does "From model to layout": four columns squeeze to two or three words a line on a phone (round 9, judge 4).
    markup = re.sub(r'(id="from-model-to-layout".*?)(<table>.*?</table>)', lambda m: m.group(1) + stack_table(m.group(2)).replace("stack checks", "stack model-table", 1), markup, count=1, flags=re.S)
    # So does the claim table, the write-up's spine: one card per claim (it is never folded, see fold below).
    markup = re.sub(r'(id="what-is-claimed-and-how-it-is-checked".*?)(<table>.*?</table>)', lambda m: m.group(1) + stack_table(m.group(2)).replace("stack checks", "stack model-table", 1), markup, count=1, flags=re.S)
    # So does the Limits table: one card per limit.
    markup = re.sub(r'(id="limits".*?)(<table>.*?</table>)', lambda m: m.group(1) + stack_table(m.group(2)).replace("stack checks", "stack limits-table", 1), markup, count=1, flags=re.S)
    components = {"playground": playground, "maple": maple, "draws": draw_results, **(extra or {})}
    for name, make in components.items():
        marker = f"<!-- {name} -->"
        if marker in markup:
            markup = markup.replace(marker, make(), 1)
    # Keep the judge guide's link independent of the Markdown renderer's whitespace.
    markup = re.sub(r'<div class="tw">(<table>\s*<thead>\s*<tr>\s*<th>Named protocol</th>.*?</table>)',
                    lambda m: '<div class="tw" id="named-protocols">' + stack_table(m[1]).replace("stack checks", "stack roles"),
                    markup, count=1, flags=re.S)
    # Long record tables (more than 10 rows) fold on the site; the full table is one click away and on GitHub.
    def fold(m):
        rows = m.group(0).count("<tr>") - 1
        what = (f"Every result of the session ({rows}), each with its weak point" if "Weak point" in m.group(0)
                else f"All {rows} checks, with their records")
        return m.group(0) if rows <= 10 or "<th>Limit</th>" in m.group(0) or "<th>Claim</th>" in m.group(0) else (f'<details class="table-fold"><summary>{what}</summary>'
                                             f'{m.group(0)}</details>')
    markup = re.sub(r'<div class="tw"><table>.*?</table></div>', fold, markup, flags=re.S)
    markup = stat_tables(markup)
    # Any other table wider than four columns stacks as labelled cards on phones too (phone check, 15 Dec): six columns
    # in 354 px broke words mid-token. A table whose rows do not match its header is left as it is.
    def wide(m):
        heads = len(re.findall(r"<th\b", m[0]))
        rows = re.findall(r"<tr>\s*<td\b.*?</tr>", m[0], re.S)
        if heads <= 4 or any(len(re.findall(r"<td\b", r)) != heads for r in rows):
            return m[0]
        return stack_table(m[0]).replace("stack checks", "stack wide", 1)
    markup = re.sub(r"<table>.*?</table>", wide, markup, flags=re.S)
    # On the site, links to the site are relative, and the board charts are the same files as on Verification and Demos.
    markup = markup.replace("https://jeddfadhley.github.io/protocol-emulator-asic/", "")
    markup = markup.replace("figures/wu-claim.svg", "figures/wu-claim-dark.svg")   # the same drawing in the site's dark colours
    markup = markup.replace("figures/wu-board-bridge.svg", "figures/board-bridge.svg")
    # Image paragraphs become figures; an italic paragraph right after an image is its caption.
    markup = re.sub(r'<p>\s*(<img [^>]*>)\s*</p>\s*<p>\s*<em>((?:(?!</p>).)*?)</em>((?:(?!</p>).)*)</p>',
                    r'<figure class="wu-fig">\1<figcaption>\2\3</figcaption></figure>', markup, flags=re.S)
    markup = re.sub(r'<p>\s*(<img [^>]*>)\s*</p>', r'<figure class="wu-fig">\1</figure>', markup)
    # Scope figures (lab session, 10 Dec): their own frame, and a phone drawing below 820 px. Sub-headings get anchors.
    markup = re.sub(r'<figure class="wu-fig">(\s*<img [^>]*src="figures/scope-)', r'<figure class="wu-fig scopefig">\1', markup)
    # The nine-protocol figure becomes cards on the site (nine_cards); the markdown and PDF keep the drawing.
    markup, n = re.subn(r'<figure class="wu-fig">\s*<img [^>]*src="figures/wu-nine-real\.svg"[^>]*>\s*(?:<figcaption>.*?</figcaption>)?</figure>',
                        lambda m: nine_cards(), markup, count=1, flags=re.S)
    assert n == 1, "the write-up's nine-protocol figure"
    markup = phone_picture(markup)
    # Wide diagrams can be opened at their native resolution on a narrow screen.
    # On phones they keep a readable width and scroll sideways inside .wu-wide (report.css) instead of shrinking.
    markup = re.sub(r'(<img [^>]*src="(figures/wu-(?:tick-ruler|timing-flow|blind-flow|neural-net)\.svg)"[^>]*>)',
                    r'<a class="wu-detail" href="\2"><div class="wu-wide">\1</div><span>View full diagram ↗</span></a>', markup)
    # The layer render becomes the 3D view (chip_figure); the render stays its still and the PDF's picture.
    markup = re.sub(r'<figure class="wu-fig">\s*(<img [^>]*src="media/render/exploded/[^>]*>)\s*<figcaption>(.*?)</figcaption></figure>',
                    lambda m: chip_figure(m[1], m[2]), markup, count=1, flags=re.S)
    # The USB keyboard run of 10 Dec: the markdown shows the screenshot and links the clip; the site plays the clip next to
    # it in the site's own player (report.js, mediaPlayer). The clip's poster is its first frame, the board.
    usb = re.search(r'<figure class="wu-fig">\s*(<img [^>]*usb-keyboard-mac-textedit\.png[^>]*>)\s*<figcaption>.*?</figcaption></figure>', markup, flags=re.S)
    if usb:
        clip = "media/board/usb-keyboard-mac"
        markup = markup.replace(usb.group(0),
            '<figure class="wu-fig usbkbd" id="usb-keyboard"><div class="pair"><div class="media"><video controls muted playsinline preload="metadata" width="960" height="540" '
            f'poster="{clip}-poster.jpg" aria-label="clip of Chronium typing into the text editor" src="{clip}.mp4"></video></div>'
            f'{usb.group(1)}</div><figcaption>The recording shows Chronium typing into a Mac’s text editor. The screenshot shows the finished text.</figcaption></figure>', 1)
    markup = re.sub(r'<h3>(.+?)</h3>', lambda m: f'<h3 id="{re.sub(r"[^a-z0-9]+", "-", re.sub(r"<[^>]+>", "", m[1]).lower()).strip("-")}">{m[1]}</h3>', markup)
    # Drawings scale to the column width on phones (no sideways scrolling; judge panel round 2).
    # The first figure is the page's opening visual, shown under the title instead of inside the first section.
    first = re.search(r'<figure class="wu-fig">.*?</figure>', markup, flags=re.S)
    hook = ""
    if first:
        hook = first.group(0).replace('class="wu-fig"', 'class="hook"', 1)
        if "wu-how-it-runs" in hook:
            hook = hook.replace("<figcaption>", phone_flow(HOW_IT_RUNS) + "<figcaption>", 1)
        markup = markup[:first.start()] + markup[first.end():]
        markup = re.sub(r'<div class="writeup-intro body">\s*</div>', "", markup)
        if "wu-claim" in hook:
            # The opening figure becomes a scroll section; the figure itself is its fallback (scrolly.py).
            # It is the page's one copy of the same-protocol contrast (judge panel round 7): the lab scope's picture
            # is evidence, not explanation, and opens the lab section instead.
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
            '<figure class="wu-fig loop"><video data-autoloop data-toggle muted loop playsinline preload="none" width="1280" height="720" '
            f'poster="{stem}-poster.png" aria-description="{still.group(1)}"><source src="{stem}.webm" type="video/webm">'
            f'<source src="{stem}.mp4" type="video/mp4"></video><figcaption>{still.group(2)} '
            '<a class="tour-cta" href="tour.html">Take the layout tour</a></figcaption>', 1)
    # The layout tour is linked from the layout section (site review, 15 Dec: the tour left the top nav).
    markup, n = re.subn(r'(<figure class="wu-fig">\s*<img [^>]*pemu-v5-pixel-exploded-hero-1280\.png[^>]*>)\s*</figure>',
                        r'\1<figcaption><a class="tour-cta" href="tour.html">Take the layout tour</a></figcaption></figure>', markup, count=1)
    # The claim is the page's H1, in the pixel font like the landing page's big line; the lead and the story follow it,
    # then the scroll moment.
    lead = inline(statement[0]).replace("https://jeddfadhley.github.io/protocol-emulator-asic/", "") if statement else "How the chip works and how it was checked."
    lead += ('<span class="print-only"><br>Jane Street × Tiny Tapeout protocol emulator competition · '
             'jeddfadhley.github.io/protocol-emulator-asic</span>')
    story = ""
    if len(statement) > 1:
        prose = render("\n\n".join(statement[1:])).replace("https://jeddfadhley.github.io/protocol-emulator-asic/", "")
        story = f'<div class="writeup wu-story"><div class="body">{prose}</div></div>'
    return doc(subtitle or "Write-up", lead, hook, contents,
               f'<article class="writeup">{markup}</article>',
               next_page("evidence.html", "evidence"), story=story)


def stack_table(body):
    """A record table becomes labelled cards on phones (the "Check it yourself" table)."""
    heads = re.findall(r"<th\b[^>]*>(.*?)</th>", body)
    def label(row):
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row.group(0), re.S)
        return "<tr>" + labelled(cells, heads) + "</tr>"
    return re.sub(r"<tr>\s*<td\b[^>]*>.*?</tr>", label, body, flags=re.S).replace("<table>", '<table class="stack checks">', 1)


def stat_tables(markup):
    """Write-up tables that are really stat lines become the site's stat blocks (big number in the pixel font, words in
    the sans). The markdown keeps its tables for GitHub. A table that no longer has the expected shape is left alone."""
    def rows(table):
        return [[re.sub(r"\s+", " ", c).strip() for c in re.findall(r"<td\b[^>]*>(.*?)</td>", r, re.S)]
                for r in re.findall(r"<tr>\s*<td\b[^>]*>.*?</tr>", table, re.S)]
    def configs(m):
        r = rows(m.group(0))
        if not all(len(c) == 2 and re.fullmatch(r"[\d,]+", c[0]) for c in r):
            return m.group(0)
        return f'<p>{m.group(1)}:</p><div class="stats">' + "".join(stat(a, b) for a, b in r) + '</div>'
    markup = re.sub(r'<div class="tw"><table>\s*<thead>\s*<tr>\s*<th>(Of the [\d,]+ shipped program configurations)</th>.*?</table></div>',
                    configs, markup, count=1, flags=re.S)
    def hardware(m):
        r = dict(c for c in rows(m.group(0)) if len(c) == 2)
        slack, checks, mem = r.get("Setup slack at 66 MHz, slow corner, template I/O constraints", ""), r.get("DRC, LVS, antenna", ""), r.get("Memories", "")
        if not (re.fullmatch(r"\+[\d.]+ ns", slack) and checks.startswith("0, 0, 0; ") and mem.startswith("three 512 × 16 SRAM blocks (programs), one ")):
            return m.group(0)
        return ('<div class="stats">' + stat(slack, "setup slack at 66 MHz, slow corner, template I/O constraints")
                + stat("0, 0, 0", "DRC, LVS and antenna errors; " + checks.split("; ", 1)[1])
                + stat("4 SRAM blocks", mem) + '</div>')
    return re.sub(r'<div class="tw"><table>\s*<thead>\s*<tr>\s*<th></th>\s*<th></th>\s*</tr>\s*</thead>\s*<tbody>\s*<tr>\s*<td>Memories</td>.*?</table></div>',
                  hardware, markup, count=1, flags=re.S)
