"""Site pages in the Chronium layout: landing, Results, Verification, Demos and Write-up.

Headline numbers come from sitenums.py (one set for every page). Long prose comes from docs/writeup.md,
which is rendered whole on the Write-up page. Text written here is kept short.
"""
import json
from pathlib import Path
import re
from html import escape, unescape

from components import DOCS, REPO, REV, draw_results, maple, maple_figure, playground, source
from results import signatures
from sumfigs import invented_grid, blind_flow, block_diagram, replay_bars, round5_grid, tests_bars
from scrolly import scrolly
from sitenums import SCORECARD, COUNT_ENUM, COUNT_GL60, COUNT_GLWIRES, COUNT_SOAK2, SOAK2_LIMIT, LANDING_CONDITION, THEOREM, WHO_AGENTS, WHO_HAD, CLAIM_HOST, CLAIM_ONE, CLAIM_SCOPE, COUNT_DECODERS, COUNT_MUTATION, COUNT_TESTS, LANDING_IS, QUALIFYING, STORY_CLAIM, BLIND_HEADLINE, BLIND_RTL, BLIND_SUBLINE, COVERED_SENTENCE, LIMITS, MEASUREMENT, N, STORY_CONDITION, LANDING_WHAT, STORY_LINE, STORY_SENTENCE, STORY_SHORT, IR_SUMMARY, TIMING_ABOVE, TIMING_CLAIM, run, t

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
          ("Gates", "the gates and wires after routing; 2,813 of 2,813 points equal"), ("Layout", "routed chip; read back from the layout file (GDS) and proved equal to the RTL"),
          ("Board", "Basys 3 FPGA; self-tests pass; 14 Dec: 13 passes, 13 failures, all published")]
HOW_IT_RUNS = [("Host", "computer or microcontroller"), ("SPI, 4 pins", "loads the programs once"),
               ("Chronium", "engines 0, 1 and 2 each run their own program"), ("20 pins", "to the device or wire (UART, USB, ...)")]


def stat(big, say, sub=""):
    """The site's one stat block: a big number or statement in the pixel font, an optional sub-line, its explanation in
    the sans under it."""
    return f'<div class="stat"><p class="big">{big}</p>' + (f'<p class="stat-sub">{sub}</p>' if sub else '') + f'<p class="say">{say}</p></div>'


def more_link(e):
    """A scorecard entry's optional second link (sitenums SCORECARD "more"), e.g. the blind test's Limits."""
    return f' · <a href="{e["more"][0]}">{escape(e["more"][1])} →</a>' if e.get("more") else ""


def evidence_strip():
    """The Why page's first-screen evidence (owner, 20 Dec: "the evidence does come too late"): three scorecard boxes,
    the same entries and style as the landing page's compact scorecard."""
    heads = ("Blind test (Round 5)", "Invented protocols", "Real devices")
    keep = [e for e in SCORECARD if e["head"] in heads]
    assert len(keep) == 3, "evidence strip: three scorecard entries"

    def card(e):
        ev = f'<a href="{REPO}/blob/{REV}/{e["link"]}">Evidence →</a>' + more_link(e)
        return (f'<div class="stat"><p class="lab">{escape(e["head"])}</p><p class="big">{t(e["key"], e["big"])}</p>'
                f'<p class="say">{escape(e["say"])} {ev}</p></div>')
    return f'<section class="scoreline scorecard why-evidence" aria-label="Evidence">{"".join(card(e) for e in keep)}</section>'


def scorecard_html(compact=False):
    """The five-number scorecard (sitenums.SCORECARD), the same block on the landing and judges pages and, as markdown,
    in README.md and docs/judges.md. Each number keeps its basis in the muted line under it; the landing (compact) drops it."""
    def card(e):
        ev = f'<a href="{REPO}/blob/{REV}/{e["link"]}">Evidence →</a>' + more_link(e)
        tail = (f'<p class="say">{escape(e["say"])} {ev}</p>' if compact else
                f'<p class="say">{escape(e["say"])}</p><p class="basis">{escape(e["basis"])} {ev}</p>')
        return f'<div class="stat"><p class="lab">{escape(e["head"])}</p><p class="big">{t(e["key"], e["big"])}</p>{tail}</div>'
    # the landing shows five (owner, 21 Dec: "drop it to 5"); Results and the README keep all of them
    LANDING_SKIP = {"programs", "blind-counted"}
    items = "".join(card(e) for e in SCORECARD if not (compact and e["key"] in LANDING_SKIP))
    five = " five" if compact else ""
    return f'<section class="scoreline scorecard{five}" id="scorecard" aria-label="Scorecard">{items}</section>'


def next_page(url, label):
    return f'<p class="next-page"><a href="{url}">Next: {escape(label)} <span aria-hidden="true">→</span></a></p>'


# ---------------------------------------------------------------- landing

def hero():
    """Lead with the programmable hardware, then state what the timing proof requires."""
    return f'''<div class="hero"><div class="hero-text">
<p class="lab entry">Jane Street × Tiny Tapeout</p>
<h1 class="pix">Chronium</h1>
<p class="desc">{escape(LANDING_WHAT)}</p>
<p class="lede">Load a short program, and it speaks a new protocol.</p>
<p class="hero-learn">After I froze the design, Claude agents working from the manual passed 27 of 30 tasks on protocols nobody had written down before, in simulation. <a href="results.html#invented">See all 30 →</a></p>
<p class="hero-learn">Its engines grew out of PIO, the Raspberry Pi Pico’s pin engine, where four state machines share 32 instructions. Each engine has 512, plus a checksum unit, a decoder for encoded signals and wait timeouts. <a href="writeup.html#extras">What the extras buy →</a></p>
<p class="hero-limits">The data being sent can make a badly written program’s signal late. A timing tool shows where. For 17 of my 48 pin programs, solvers proved it can’t. <a href="writeup.html#limits">What it leaves out →</a></p>
<p class="hero-actions"><a class="pix-btn" href="judges.html">Why Chronium?</a>
<a class="pix-btn secondary" href="writeup.html">Read the write-up</a></p>
<p class="hero-status">FPGA · No silicon yet · <a href="playground/index.html">Playground →</a></p></div>
{why_video(flourish=True)}</div>'''   # owner, 21 Dec: the video sits in the first screen; the timing figure left the front page (it is in the write-up and the video)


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
    items = "".join(stat(t(key), f'{say} <a href="results.html#{anchor}">{label}</a>', title)
                    for key, title, say, anchor, label in tests)
    return f'''<section class="home-tests"><h2>Can it learn a new protocol?</h2>
<p>The test covered transmitters for {t("blind-new-count")} sigrok decoders with no existing Chronium program.
The targets included {t("blind-new")}. <a href="results.html">Compare all results →</a></p>
<div class="stats">{items}</div></section>'''


def protocol_row():
    """The front page's demos strip (owner, 21 Dec: "make this into a simple demos bit"): four real things the FPGA board
    did, each a poster from the Demos page with one line, linking to its card there. Keeps id="protocols"."""
    tiles = [("media/video/title-poster.png", "Video", "Three engines draw 640 × 480 VGA, with no video hardware.", "demos.html#video",
              "Chip video: CHRONIUM over a striped sun"),
             ("media/board/band-basys3-amp-poster.jpg", "A band", "Three engines play chords, melody and drums into a guitar amp.", "demos.html#audio",
              "The FPGA board playing into a guitar amp"),
             ("media/board/usb-keyboard-card-poster.jpg", "USB keyboard", "One engine typed into a Mac. Host software supplied the key codes.", "demos.html#lab",
              "The FPGA board typing into a Mac text editor"),
             ("media/board/scope-grid-clip-poster.jpg", "UART on the scope", "Every edge lands on the 8.64 µs grid, whatever the byte.", "demos.html#lab",
              "An oscilloscope screen: UART edges on evenly spaced lines")]
    cards = "".join(f'<a class="demo-tile" href="{href}"><img src="{img}" loading="lazy" decoding="async" alt="{escape(alt)}">'
                    f'<b>{escape(head)}</b><span>{escape(say)}</span></a>' for img, head, say, href, alt in tiles)
    return f'''<section class="proto" id="protocols"><h2>Demos on the FPGA board</h2>
<p>The {t("programs")} programs include four shortened variants and span {t("protocols")} protocols.
<a href="new-protocols.html#every-program-with-its-size">Browse the firmware →</a> <a href="demos.html">All demos →</a></p>
<div class="demo-tiles">{cards}</div></section>'''


def limits_list():
    """The canonical four limits (sitenums.LIMITS), the same words on every page."""
    return '<ul class="limits">' + "".join(f"<li>{escape(l)}</li>" for l in LIMITS) + '</ul>'


# Old links into the former single long page. index.html sends these hashes to their new pages.
OLD_ANCHORS = {
    "evidence": "verification.html", "verification": "verification.html", "reproduce": "writeup.html#check-it-yourself",
    "limits-and-reproduction": "writeup.html#what-it-does-not-do", "the-timing-guarantee": "verification.html#timing-proof",
    "protocol-draw-results": "results.html", "maple-bus": "results.html#maple-bus",
    "hardware-and-area": "writeup.html#hardware-and-area", "limits": "writeup.html#what-it-does-not-do", "serial-playground": "playground/index.html", "timing": "playground/index.html",
}


def landing():
    redirects = ('<script>(function(){var m=' + json.dumps(OLD_ANCHORS) + ',h=location.hash.slice(1);'
                 'if(m[h])location.replace(m[h]);})();</script>')
    # Owner's site review (10 Dec): the interactive timing figure repeated the hero figure and is gone from this page.
    # It lives in the playground, one button away.
    # owner, 21 Dec: the video sits in the hero beside "Read the write-up"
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
    "reflex": "Traced from Rohde & Schwarz RTB2004 screenshots. Chronium’s answer rises inside the same one-clock band in all three traffic cases. The band marks where each answer starts; the slow climb after it is the wire charging, not timing.",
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
    return re.sub(r'<img [^>]*?src="figures/(scope-[a-z]+|wu-board-reflex|wu-nine-real|wu-pico|v5-block-diagram)\.svg"[^>]*>', one, markup)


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

# The cap on a station's card (owner, 16 Dec, with the Firmware proofs card as the longest allowed): "Shows" is at most
# two sentences and about 30 words, "Doesn't cover" is one short sentence, and "Record" has at most three links. The
# full detail is in docs/verification.md, which a card links as "Full detail". evidence_table() asserts the cap.
CARD_SHOWS_WORDS, CARD_GAP_WORDS, CARD_LINKS = 18, 20, 3


def evidence_detail():
    """Every check, trimmed to the card cap: (method, what it shows, the one thing it does not cover, records)."""
    full = source("docs/verification.md", "Full detail")
    return [
        ("Pad-timing proof (induction)",
         f"On all {t('pad-outputs')} protocol output pads of two whole chips, the instants a pin can change are the same for all data. "
         "A formally verified checker confirmed the proof’s certificate.",
         f"The {t('timing-flagged')} programs flagged by the assembler, and it assumes matching branch and wait decisions.",
         run("pad-run", "Pad proof") + " · " + f'<a href="{REPO}/blob/main/formal/certificates/RESULTS-P-2026-12-16.md">Certificate</a>' + " · " + full),
        ("Per-program proofs",
         f"The solver proved {t('ni-all-pass')} qualifying programs end to end without assuming their branch and wait decisions agree; a declared follow-up proved the rest. "
         "A formally verified checker confirmed every certificate.",
         "Which programs qualify comes from the tested, unproved timing tool.",
         run("ni-all-run", "Program proofs") + " · " + f'<a href="{REPO}/blob/main/formal/certificates/RESULTS-N17-2026-12-17.md">Certificates</a>' + " · " + full),
        ("Taint rule, every program",
         "One unbounded proof on the whole-chip RTL covers every program passing the taint rule. "
         "Data can change a pad’s value, never the clock or half clock it changes on.",
         "Programs outside the rule, multiply-unit instructions, outside circuits that echo an output, the SPI serial path, the memories and anything below the RTL; it has no certificate.",
         f'<a href="{REPO}/blob/main/formal/oblivious-chip-loop/RESULTS-2026-12-18.md">Results</a>' + " · " + f'<a href="{REPO}/actions/runs/50549831784">Public run</a>' + " · " + full),
        ("Accepted programs, tried by a solver",
         f"The tools try to prove each program the timing tool accepts, with no hand-written setup. "
         f"Of {N['certify-proved'].split()[-1]}, {N['certify-proved'].split()[0]} are proved, {t('certify-unresolved')} are unresolved and none is refuted.",
         "The ten unresolved programs, and other pin maps, clock dividers and engines.",
         f'<a href="{REPO}/blob/main/docs/certify-results.md">Results</a>' + " · " + f'<a href="{REPO}/blob/main/formal/certify/RULES-2026-12-16.md">Rules</a>' + " · " + full),
        ("Firmware proofs (bounded)",
         f"{t('firmware-proofs')} shipped programs (UART transmit and receive, SPI, I²C, Ethernet, WS2812, IrDA, SENT) produce exactly the "
         "signal their protocol requires, for any data. Planted program bugs are caught.",
         "Runs longer than one or two frames, and the other programs.", source("formal/prog/run.sh", "Runner")),
        ("Timing tool (exhaustive check)",
         f"A bounded exhaustive check ran {t('enum-variants')} program variants built from six instruction sets. "
         f"The timing tool passed {N['enum-qualified']} of them, and the data changed the timing of none.",
         f"Longer programs, and the tool is tested, not proved; it could not finish {t('enum-incomplete')} variants, which count as not qualified.",
         source("docs/timing-soundness.md", "Method") + " · " + full),
        ("Lockstep against the model",
         f"RTL equals the Python model on every clock: {t('lockstep-ci')} in every CI run, and {t('long-clocks')} random clocks in the long run.",
         "A mistake shared by the model and the RTL, and the SPI interface.", run("long-run", "Long run")),
        ("Chip tests over SPI",
         "Real firmware runs on the whole chip through the SPI pins against our own device models. "
         "On the gates with cell delays, 178 of the tests run and all 178 pass.",
         "The device models are the project’s own.", run("test-run", "CI run") + " · " + full),
        ("Mutation testing",
         f"Of the {t('mutate-survivors')} survivors, {t('mutate-equivalent')} cannot change behaviour (12 proved, 3 argued) and "
         f"{t('mutate-gaps')} were test gaps, now covered. The tests also caught {t('mutants')} hand-written planted bugs.",
         "Hand-written bugs come from the same authors as the tests.",
         run("mutate-blind-run", "Declared run") + " · " + run("mutate-run", "Run after the 5 tests") + " · " + full),
        ("Layout read back from the GDS",
         f"KLayout extracts the circuit from the signed-off GDS, and the read-back netlist is proved equal to the RTL in {t('layout-eq-checks')} checks. "
         f"The check caught {t('layout-eq-faults')} planted layout faults.",
         "The SRAM blocks are black boxes.",
         run("layout-eq-run", "Run") + " · " + source("docs/layout-eq.md", "Method") + " · " + full),
        ("Gates equal RTL; gate-level simulation",
         f"The routed netlist is sequentially equivalent to the RTL at {t('eq-points')} comparison points. "
         f"With sign-off cell delays, the chip tests pass at all three corners at {t('gl-timed-clock')}: {t('gl-timed-count')}.",
         "Clock speed, which rests on static timing analysis; the three-corner runs have untimed SRAM macros, no wire delays and no setup or hold checks.",
         run("eq-run", "Equivalence run") + " · " + run("gl-timed-run", "Timed run") + " · " + full),
        ("Blind transmitters (sigrok)",
         f"In Round 5, {t('round5')} transmitters passed every judge: the model, sigrok-cli and the RTL, with no host help. "
         "The agents had no decoder source, no judge and none of my program files.",
         f"Real devices; the checks rejected {t('round5-controls')} deliberately altered copies, and {t('round5-controls-weak')} wrong ones passed.",
         '<a href="results.html">Results</a> · ' + source("stranger/ROUND5-RESULTS.md", "Round 5") + ' · ' + full),
        ("FPGA board (Basys 3)",
         f"In Round 8, {t('round8')} blind transmitters decoded from the board's pins, by both judges. "
         "Real devices exchanged data over all nine competition protocols. PS/2 failed once, then passed on a rerun.",
         "Data independence, which the proof covers; this is one FPGA board, probed every 5 ns.",
         '<a href="#on-the-board">Below</a> · ' + source("docs/lab-2026-12-14.md", "Lab log") + ' · ' + full),
        ("Layout sign-off",
         f"The layout, {t('tile')}, passes the template STA at {t('signoff-clock')}. Setup passes at {t('run-clock')} under our own constraints: "
         f"worst setup slack {N['sdc-50-worst']} over every corner, pad delay and duty cycle.",
         f"Clocks above {t('run-clock')}, where our own constraints can miss, real pad loads and delays, and input hold, which is negative if an input changes at the clock edge.",
         run("signoff-run", "gds run") + " · " + source("docs/v5-layout-notes.md", "Sign-off table") + " · " + full),
    ]


# Owner, 19 Dec: a box holds one or two short sentences. Each card is one sentence on what the check shows and one on what
# it does not cover, in the order of evidence_detail(); the full result is in docs/verification.md ("Full detail").
def evidence_plain():
    return [
        ("If the program takes the same path for any data, data can’t move a pin change.",
         f"The {t('timing-flagged')} programs flagged by the assembler, delay in the pin circuits (pads), glitches, SPI MISO and the memories."),
        (f"Qualifying programs proved end to end, {t('ni-all-unknown')} of them in a declared follow-up.",
         "Which programs qualify comes from the tested, unproved timing tool."),
        ("One proof covers every program where no branch or wait depends on the data.",
         "Multiply-unit instructions, outside circuits that echo an output, the SPI serial path, the memories, and anything below the RTL."),
        ("Programs the timing tool accepts, proved with no hand-written setup.",
         f"The {t('certify-unresolved')} unresolved programs, and other pin maps, clock dividers and engines."),
        ("Eight shipped programs send or read the right signal for any data, within each check’s limits.",
         "Runs longer than two frames, Ethernet frames beyond 18 bits, and the other programs."),
        ("Data moved no pin change in any short program variant the tool passed.",
         f"Longer programs, and the {t('enum-incomplete')} variants the tool could not finish."),
        ("The hardware design (RTL) and the Python model ran side by side and never disagreed.",
         "A mistake shared by the model and the RTL, and the SPI interface."),
        ("Chip tests pass on the RTL, running real firmware through the SPI pins; 1 optional test is skipped.",
         "The device models are the project’s own."),
        ("A tool planted bugs in the design, and the tests caught most of them.",
         "Hand-written bugs come from the same authors as the tests."),
        ("Every wire read back from the finished layout file matches the circuit it should be.",
         "The SRAM blocks are black boxes."),
        ("A solver compared the final gates with the design at every point, and all were equal.",
         "Clock speed, which rests on static timing analysis."),
        ("Transmitters by fresh AI agents passed every judge in Round 5, in simulation.",
         f"Real devices, and {t('round5-controls-weak')} deliberately altered copies that were wrong but passed."),
        ("The board’s answers to an input fell in a band one clock wide, about 82 ns after it.",
         "Data independence, which the proof covers, and program writes, when 8 of 20,000 edges came one clock later."),
        ("At the design clock, every path in the layout settles in time under my own constraints.",
         "Faster clocks, real pad loads, and input hold, which is negative if an input changes at the clock edge."),
    ]


def evidence_rows():
    """(method, plain shows, shows, does not cover, record). The plain sentence is the layer's one line; the full text sits
    under it when the layer opens. A short "does not cover" is already one sentence, so it is not repeated."""
    # One "does not cover" paragraph a layer (design review, 15 Dec: two versions of the same caveat read as unfinished).
    # The full text holds every gap; the plain one is the short form of the same list, so only the full one is shown.
    return [(m, p, f'<p>{g}</p>', link)
            for (m, _, _, link), (p, g) in zip(evidence_detail(), evidence_plain(), strict=True)]


# The evidence line (owner, 16 Dec: a subway map in place of the tower). One line runs through the checks as stations,
# from the model to the FPGA board, one row a band; it turns at each row's end and ends at a dashed Silicon terminus.
# A station opens its card (label, big result, one line), and the card shows what the check does not cover (orange, the
# odd-case colour), the full result and its records. Without script every card shows under the map.
# Check: (band, method as in evidence_detail, big result, anchor id), in the direction of travel.
LINE = [("Model and RTL", "Lockstep against the model", lambda: t("long-clocks") + " clocks", ""),
        ("Model and RTL", "Chip tests over SPI", lambda: t("chip-tests-pass"), ""),
        ("Model and RTL", "Mutation testing", lambda: t("mutate-blind"), ""),
        ("Proofs", "Firmware proofs (bounded)", lambda: t("firmware-proofs") + " programs", ""),
        ("Proofs", "Timing tool (exhaustive check)", lambda: t("enum-variants") + " variants", "tool-tests"),
        ("Proofs", "Pad-timing proof (induction)", lambda: t("pad-outputs") + " outputs", "timing-proof"),
        ("Proofs", "Accepted programs, tried by a solver", lambda: t("certify-proved"), ""),
        ("Proofs", "Taint rule, every program", lambda: "Whole chip", ""),
        ("Proofs", "Per-program proofs", lambda: t("ni-proved-total"), ""),
        ("Gates and layout", "Gates equal RTL; gate-level simulation", lambda: t("eq-points") + " of " + t("eq-points"), "timed-gates"),
        ("Gates and layout", "Layout read back from the GDS", lambda: t("layout-eq-nets") + " nets", ""),
        ("Gates and layout", "Layout sign-off", lambda: t("run-clock"), ""),
        ("Outside judges and board", "Blind transmitters (sigrok)", lambda: t("round5"), "blind-rules"),
        ("Outside judges and board", "FPGA board (Basys 3)", lambda: t("reflex-band"), "")]
# The name on the map and the card, in the write-up's words (owner OK, 20 Dec); the key above is the record's name for it.
LINE_NAME = {"Lockstep against the model": "Same as the model on every clock", "Chip tests over SPI": "Whole-chip tests",
             "Mutation testing": "Bugs planted on purpose", "Firmware proofs (bounded)": "Programs proved to send or read the right signal",
             "Timing tool (exhaustive check)": "The timing tool, tested", "Pad-timing proof (induction)": "Data can’t move a pin change",
             "Accepted programs, tried by a solver": "Programs the tool accepts", "Taint rule, every program": "The rule, proved on the whole chip",
             "Per-program proofs": "17 programs, each proved", "Gates equal RTL; gate-level simulation": "Gates match the design",
             "Layout read back from the GDS": "Layout matches the gates", "Layout sign-off": "Clock speed",
             "Blind transmitters (sigrok)": "The blind test", "FPGA board (Basys 3)": "A real board (FPGA)"}
assert LINE_NAME.keys() == {m for _, m, _, _ in LINE}
# How many cases each check covers, shown on its card as three squares and a word (owner's card, 16 Dec):
# 1 = a sample of cases; 2 = every item of a finite list (nets, paths, points, short cases, a bounded run); 3 = all data.
LINE_COVER = {"Lockstep against the model": (1, "A sample"), "Chip tests over SPI": (1, "A sample"),
              "Mutation testing": (1, "A sample"), "Firmware proofs (bounded)": (2, "Within a bound"),
              "Timing tool (exhaustive check)": (2, "Every short case"), "Pad-timing proof (induction)": (3, "All data"),
              "Accepted programs, tried by a solver": (3, "All data"), "Taint rule, every program": (3, "All data"),
              "Per-program proofs": (3, "All data"), "Gates equal RTL; gate-level simulation": (2, "Every point"),
              "Layout read back from the GDS": (2, "Every net"), "Layout sign-off": (2, "Every path"),
              "Blind transmitters (sigrok)": (1, "A sample"), "FPGA board (Basys 3)": (1, "A sample")}
# Band colours, a sunset in the direction of travel: violet, magenta, coral, gold. None is a status colour.
LINE_COLOURS = ["#9B6BFF", "#E23CF2", "#FF5C4D", "#FFE45C"]
LINE_COLS, LINE_ROW, LINE_DOT, LINE_EDGE = 12, 206, 64, .16    # grid columns; row height, dot height in px; turn inset


def evidence_table():
    rows = {m: r for m, *r in evidence_rows()}
    assert sorted(rows) == sorted(m for _, m, _, _ in LINE), "every check is one station"
    bands = []
    for band, *check in LINE:
        if not bands or bands[-1][0] != band:
            bands.append((band, []))
        bands[-1][1].append(check)
    assert len(bands) == len(LINE_COLOURS)
    # Places: each row is one band, its stops evenly spaced over the full width; rows run left, right, left, right.
    # The Silicon terminus is one more stop in the last row.
    places = []                                    # (band index, first column, row, columns spanned)
    for r, (_, checks) in enumerate(bands):
        n = len(checks) + (r == len(bands) - 1)
        assert LINE_COLS % n == 0, "the stops of a row must divide the grid"
        span = LINE_COLS // n
        places += [(r, k * span if r % 2 == 0 else LINE_COLS - (k + 1) * span, r, span) for k in range(n)]
    cx, y = (lambda q: q[1] + q[3] / 2), (lambda q: q[2] * LINE_ROW + LINE_DOT)
    defs, paths = [], []
    for i in range(1, len(places)):
        a, b = places[i - 1], places[i]
        ink = LINE_COLOURS[b[0]]
        if a[2] == b[2]:
            d = f"M{cx(a):g} {y(a)}H{cx(b):g}"
        else:                                      # a turn into the next band: out to the edge, down and back, blending
            edge = LINE_COLS - LINE_EDGE if cx(a) > LINE_COLS / 2 else LINE_EDGE
            d = f"M{cx(a):g} {y(a)}H{edge:g}V{y(b)}H{cx(b):g}"
            defs.append(f'<linearGradient id="sw-g{i}" gradientUnits="userSpaceOnUse" x1="0" y1="{y(a)}" x2="0" y2="{y(b)}">'
                        f'<stop offset="0" stop-color="{LINE_COLOURS[a[0]]}"/><stop offset="1" stop-color="{ink}"/></linearGradient>')
            ink = f"url(#sw-g{i})"
        dash = ' stroke-dasharray="10 8" opacity=".7"' if i == len(places) - 1 else ""
        paths.append(f'<path vector-effect="non-scaling-stroke" d="{d}" stroke="{ink}"{dash}/>')
    height = len(bands) * LINE_ROW
    svg = (f'<svg class="sw-line" viewBox="0 0 {LINE_COLS} {height}" preserveAspectRatio="none" aria-hidden="true" fill="none" '
           f'stroke-width="6" shape-rendering="crispEdges" style="height:{height}px"><defs>{"".join(defs)}</defs>{"".join(paths)}</svg>')
    stops, cards, last = [], [], None
    words = lambda html: len(re.sub(r"<[^>]+>", "", html).split())
    sentences = lambda html: len(re.findall(r"[.!?](?:\s|$)", re.sub(r"<[^>]+>", "", html)))
    for n, ((band, method, big, anchor), (b, c, r, span)) in enumerate(zip(LINE, places), 1):
        plain, gap, link = rows[method]
        assert words(plain) <= CARD_SHOWS_WORDS and sentences(plain) == 1, f"{method}: the card says more than one short sentence"
        assert words(gap) <= CARD_GAP_WORDS and sentences(gap) == 1, f"{method}: Doesn't cover must be one short sentence"
        assert link.count("<a ") <= CARD_LINKS, f"{method}: Record has more than {CARD_LINKS} links"
        key = "ev-" + re.sub(r"[^a-z0-9]+", "-", method.lower()).strip("-")
        ink, cls, style, tag = LINE_COLOURS[b], "sw-stop", f"--c:{LINE_COLOURS[b]}", ""
        if b != last:                              # the band's name sits on the line where the band starts
            side = " sw-tr" if c + span == LINE_COLS else " sw-tl" if c == 0 else ""
            tag = f'<span class="sw-band{side}"><b>{b + 1}</b>{band}</span>'
            if b:
                cls, style = cls + " sw-zs", style + f";--p:{LINE_COLOURS[b - 1]}"
        elif n > 1:                                # an arrowhead on the line, in the direction of travel
            cls += " sw-r" if places[n - 2][1] < c else " sw-l"
        last = b
        stops.append(f'<li class="{cls}" style="{style};grid-column:{c + 1}/span {span};grid-row:{r + 1}">{tag}'
                     f'<button class="sw-st" type="button" data-ev="{key}" aria-expanded="false" aria-controls="{key}">'
                     f'<span class="sw-n" aria-hidden="true">{n:02d}</span><span class="sw-name">{LINE_NAME[method]}</span>'
                     f'<span class="sw-big">{big()}</span></button></li>')
        ident = f' id="{anchor}"' if anchor else ""
        level, word = LINE_COVER[method]
        met = (f'<span class="met"><span class="msq" aria-hidden="true">{"".join("<i class=on></i>" if k < level else "<i></i>" for k in range(3))}</span>'
               f'<span class="mw">{word}</span></span>')
        cards.append(f'<li class="layer"{ident} style="--c:{ink}">'
                     f'<button class="layer-head" type="button" aria-expanded="true" aria-controls="{key}">'
                     f'<span class="lvl" aria-hidden="true">{n:02d}</span><span class="lab">{LINE_NAME[method]}</span>'
                     f'<span class="big">{big()}</span><span class="say">{plain}</span>{met}<span class="tog" aria-hidden="true"></span></button>'
                     f'<div class="layer-more" id="{key}"><div class="gap"><p class="lab">Doesn’t cover</p>{gap}</div>'
                     f'<p class="rec"><span class="lab">Record</span> {link}</p></div></li>')
    b, c, r, span = places[-1]
    stops.append(f'<li class="sw-stop sw-end" style="--c:{LINE_COLOURS[b]};grid-column:{c + 1}/span {span};grid-row:{r + 1}">'
                 f'<span class="sw-st"><span class="sw-n" aria-hidden="true">&nbsp;</span><span class="sw-name">Silicon</span>'
                 f'<span class="sw-big">Not made yet</span></span></li>')
    return ('<p class="subway-note">Follow the line from the Python model to a real board. Each stop is one check, and silicon comes last because no chip has been made. '
            'Pick a stop to see what it shows, what it misses and its record.</p>'
            f'<div class="subway" data-subway style="--H:{LINE_ROW}px;--dy:{LINE_DOT}px">'
            f'<div class="sw-wrap">{svg}<ol class="sw-stops">{"".join(stops)}</ol></div>'
            f'<ol class="sw-panel"></ol><ol class="sw-cards">{"".join(cards)}</ol></div>')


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
    extra = ('<ul class="limits"><li>Timed gate level leaves out three long bit-error-rate tests; the SRAM memory blocks run untimed, because the simulator, Icarus, cannot read their entries in the delay file (SDF). '
             + run("gl-timed-run", "Timed run") + '</li><li>One later check timed the memories with my own model. One chip test failed at slow and fast: an input synchroniser’s first flip-flop went unknown in simulation. It passed with timing checks removed from those 16 flip-flops only. ' + f'<a href="{REPO}/blob/main/test/silicon-checks/README.md">Record</a></li><li>' + escape(SOAK2_LIMIT) + '</li><li>The board replay of every shipped program ran on an FPGA board, not the chip. It was one board and one run, with a player and recorder added to the bitstream.</li><li>The lockstep test is only as good as the model, which was written from the same specification.</li></ul>')
    # Owner, 20 Dec: "holy wall of text". One short card a limit; the full wording (sitenums.LIMITS) is in the fold.
    solved, accepted = N["certify-proved"].split(" of ")
    assert int(accepted) - int(solved) == int(N["certify-unresolved"])
    cards = [("The chip", "Not made yet", "Every board result here comes from an FPGA running the same design."),
             ("Timing guarantee", f"{N['timing-fixed']} of {N['timing-writers']}", f"Only programs whose branches and waits ignore the data. The tool flags the other {N['timing-flagged']}."),
             ("Outside the proof", "Memories", "It also skips the multiply unit, the SPI port’s timing, glitches and pad delays."),
             ("Unresolved proofs", f"{N['certify-unresolved']} of {accepted}", "The solver couldn’t settle these programs. It found none of them wrong."),
             ("The blind test", "Simulated", "Round 5 ran in simulation. sigrok read 37 earlier transmitters from the board’s pins."),
             ("Fast UART receive", "4 stray bytes", f"At {N['uart-rx-fail-rate']}, the message arrived with four extra bytes."),
             ("Clock", N["run-clock"], "Faster may not work. At 60 MHz, one slow-corner check misses by 0.101 ns."),
             ("Host writes", f"{N['spi-write-clocks']} clocks", "One write over SPI is too slow to feed two earlier open-book programs, FlexRay and LFAST."),
             ("Model and design", "One manual", "Both were written from the same specification, so they could share a mistake.")]
    for _, _, say in cards:
        assert len(say.split()) <= 18, say
    grid = '<ol class="rounds">' + "".join(f'<li><span class="lab">{a}</span><b class="big">{b}</b><p>{escape(c)}</p></li>' for a, b, c in cards) + '</ol>'
    return (grid + '<details class="blind-rules"><summary>Every limit in full</summary>'
            '<p>Two terms below. Slack is the time a signal has to spare. A two-flop synchroniser is two flip-flops in a row that line an outside signal up with the chip’s clock.</p>'
            + limits_list() + extra + '</details>'
            + '<p><a href="results.html#draws-on-the-chip">FlexRay and LFAST on the chip</a> · '
            + source("docs/verification.md", "Full verification records") + '</p>')


def bridge_figure(width):
    """The DMX-to-WS2812 bridge on the board (owner, 16 Dec: "a bridge diagram"; draft C chosen). A small pixel chip,
    DMX512 in on pin 10 and WS2812 out on pin 13 (docs/bridge.md), beside three boxes in the box standard. The words
    are the old sentence's; the six cells under the spread are the six 20 ns clocks of the 120 ns prediction."""
    pf = 'font-family="Chronium Pixel, ui-monospace, Menlo, monospace" letter-spacing="1"'
    pins = "".join(f'<rect x="62" y="{52 + 28 * i}" width="14" height="8"/><rect x="284" y="{52 + 28 * i}" width="14" height="8"/>'
                   for i in range(8))
    blocks = "".join(
        f'<rect x="100" y="{y}" width="160" height="46" fill="{fill}" stroke="{ink}" stroke-width="2"/>'
        f'<text x="180" y="{y + 28}" fill="{ink}" font-size="14" text-anchor="middle" {pf}>{name}</text>'
        for y, name, fill, ink in ((74, "ENGINE 0", "#3A2232", "#FF7AC8"), (140, "PACKET RAM", "#2A2238", "#C9A0FF"),
                                   (206, "ENGINE 1", "#3A2232", "#FF7AC8")))
    chip = (f'<svg class="brc-svg" viewBox="-30 0 420 300" role="img" aria-label="A chip with DMX512 entering on pin 10 and '
            f'WS2812 leaving on pin 13. Inside, engine 0 feeds the packet RAM and engine 1 reads it." shape-rendering="crispEdges">'
            f'<rect x="-30" width="420" height="300" fill="#1C1920"/><g fill="#E9E7EC">{pins}</g>'
            f'<rect x="76" y="34" width="208" height="232" fill="#100D12" stroke="#6E6878" stroke-width="2"/>'
            f'<rect x="76" y="34" width="12" height="12" fill="#6E6878"/>'
            f'<text x="180" y="60" fill="#FFAA55" font-size="14" text-anchor="middle" {pf}>CHRONIUM</text>{blocks}'
            f'<g stroke="#E9E7EC" stroke-width="2" fill="none"><path d="M180 120v14M180 186v14"/><path d="M-22 98h116M266 230h116"/></g>'
            f'<g fill="#E9E7EC"><path d="M174 130h12l-6 8zM174 196h12l-6 8zM92 92v12l8-6zM374 224v12l8-6z"/></g>'
            f'<rect x="62" y="94" width="14" height="8" fill="#FFAA55"/><rect x="284" y="226" width="14" height="8" fill="#FFAA55"/>'
            f'<text x="-24" y="86" fill="#E9E7EC" font-size="14" {pf}>DMX512</text><text x="-24" y="120" fill="#ABA6B2" font-size="13">pin 10</text>'
            f'<text x="384" y="218" fill="#E9E7EC" font-size="14" text-anchor="end" {pf}>WS2812</text>'
            f'<text x="384" y="252" fill="#ABA6B2" font-size="13" text-anchor="end">pin 13</text></svg>')
    ok, odd = '<i class="brc-mk brc-ok" aria-hidden="true"></i>', '<i class="brc-mk brc-odd" aria-hidden="true"></i>'
    six = '<span class="brc-six" aria-hidden="true">' + "<i></i>" * 6 + '</span>'
    cards = (f'<li><span class="lab">{ok}Frames</span><span class="big">{t("bridge-board")}</span>'
             f'<p class="say">DMX frames produced a WS2812 edge.</p></li>'
             f'<li><span class="lab">{ok}Spread</span><span class="big">{width}</span>{six}'
             f'<p class="say">The fitted spread, against a prediction of 120 ns.</p></li>'
             f'<li><span class="lab">{odd}Predicted start</span><span class="big">1 clock late</span>'
             f'<p class="say">The predicted start was one clock late.</p></li>')
    return (f'<figure class="brc" id="bridge"><div class="brc-grid">{chip}<ol class="brc-cards">{cards}</ol></div>'
            f'<figcaption><b>Bridge.</b> One engine receives DMX512 lighting data and a second sends it on as WS2812 LED data, on the FPGA board. This probe measured timing only. '
            f'<a href="figures/board-bridge.svg">Bridge chart</a></figcaption></figure>')


def on_the_board():
    from board import numbers
    b = numbers()
    w = lambda band: f'{band["width_ns"]:.1f} ± {band["width_sd_ns"]:.1f} ns'
    probe = rev_source("board-probe-rev", "docs/board-probe.md", "Probe method and wiring")
    fix = f'<a href="{REPO}/commit/{N["vga-fix-rev"]}">fix</a>'
    return f'''<p>An FPGA is a chip you can rewire. Mine, a Basys 3 board, runs the same design as the layout at 50 MHz. It is the closest I can get before silicon.</p>
<p id="lab-14-dec"><b>Real devices and blind transmitters, 14 December.</b> I declared each run before it started and published every result: {t("lab14-record-pass")} passes and {t("lab14-record-fail")} failures. Earlier blind transmitters ran on the board again, and a pass needed both judges, two separate runs of sigrok. {t("round7c")} passed in Round 7c, the first complete run and the one that stands. {t("round7d")} passed in Round 7d, a partial rerun that ran {t("round7d-ran")}. <a href="bench.html">The test matrix</a> · <a href="{REPO}/blob/{REV}/docs/lab-2026-12-14.md">Lab record</a> · <a href="results.html#round-7">Rounds 7c and 7d</a></p>
<p><b>A Mac as the USB host, 10 December.</b> That evening the board ran the shipped keyboard program on a Mac’s USB port. The Mac enumerated it at low speed, listed it as a keyboard and took every key report of the 530 characters it typed. One engine did the wire protocol and every timed answer. Python on the same Mac chose the descriptors and the key codes. Two runs, one Mac. <a href="writeup.html#usb-keyboard">Picture and clip</a> · <a href="{REPO}/blob/main/test/board/2026-12-10-usb-keyboard-mac-session/README.md">Records</a></p>
<p id="lab-devices"><b>A lab scope, 10 December.</b> I tested the board in a university lab with a Rohde &amp; Schwarz RTB2004 oscilloscope and four real devices. An SGTL5000 audio codec and an RP2040’s I²C block answered over I²C, and an lwIP network stack answered 10 of 10 pings over 10 Mbit/s Ethernet frames. This is an FPGA, not silicon, and the scope numbers come from single captures and screenshots, not statistics. <a href="writeup.html#a-scope-and-real-devices-10-december">Device tests in the write-up</a> · <a href="{REPO}/blob/main/docs/verification.md#lab-session-10-december-every-result">Every result with its weak point</a> · <a href="{REPO}/tree/main/test/board/2026-12-10-lab">Data and logs</a></p>
{scope_figure("grid")}
{scope_figure("zoom")}
<p><b>Reflex.</b> Reflex is a short program that answers an input edge with an output edge. Predicted: a band one clock (20 ns) wide under host traffic. The manual names one exception: a host write to a running engine’s program memory stalls it for one clock. Measured: {t("reflex-none", w(b["none"]))} with no traffic, {t("reflex-hammer", w(b["hammer"]))} under heavy host traffic. Each width is fitted to 5,000 or more edges. While the host rewrote program memory, 8 of 20,000 edges came one clock later, as that exception allows. This test measures the delay from an input to its answer, not whether data moves an edge. On the lab scope the band was 20.8 ns wide in all three traffic cases, read from screenshots (about ±2 ns, no event count). {source("docs/board-probe.md", "Method and data")}</p>
{scope_figure("reflex")}
{bridge_figure(t("bridge-width", w(b["bridge"])))}
<details class="blind-rules"><summary>Self-tests, long runs and captures</summary><p>The same chip RTL as the layout runs on a Basys 3 FPGA board at 50 MHz. {t("board-bringup", "The host reads the chip ID (0x5045) and the clock (50.000 MHz), and every on-chip self-test passes: UART loopback, record and replay (24 edges, every interval exact), USB loopback and Ethernet loopback.")} {run("fpga-run", "Bitstream build")}</p>
<p>Timing was measured with a XIAO RP2040 whose PIO samples the pins every 5 ns. It is a sampled edge timer: it reports whole samples of a logic level, not voltages or rise times. {probe}</p>
<div class="tw"><table class="stack"><thead><tr><th>Test on the board</th><th>Result</th></tr></thead><tbody>
<tr><td data-label="Test">Bit-error test through the on-chip loopback, with the standard pseudo-random bit patterns PRBS-7 and PRBS-15, at 142 kbit/s</td><td data-label="Result">{t("board-bert", "131 million bits, 0 errors")}</td></tr>
<tr><td data-label="Test">Two overnight soaks, 9-10 and 11 December: three engines in lockstep with the model, and a bit-error test through the on-chip loopback</td><td data-label="Result">{t("soak-ticks")} and {t("soak2-ticks")} lockstep ticks, {t("soak2-mismatches")} mismatches. {t("soak-bert-bits")} and {t("soak2-bert-bits")} bits, {t("soak2-bert-errors")} errors. Lost USB replies: {t("soak-reruns")}, then {t("soak2-reruns")}. {source("docs/board-soak.md", "First")} · {source("docs/board-soak-2026-12-11.md", "Second")}</td></tr>
<tr><td data-label="Test">Every program on the board, 15 December: the test inputs of each shipped program and each blind hand-in before Round 5 played into the board at {t("run-clock")}, every output change recorded with its clock number and compared with the model's trace</td><td data-label="Result">{t("boardall-units")} units match the model, {t("boardall-diffs")} differences. One blind hand-in was left out before the run because it does not load. {source("test/board/2026-12-15-board-all/README.md", "Witness")} · {source("test/board/declarations/2026-12-15-board-all.md", "Declaration")}</td></tr>
<tr><td data-label="Test">Glitch test: the UART receiver hit with glitches, compared with the prediction from its program</td><td data-label="Result">{t("board-xray", "0 of 20,153 cells differ")}</td></tr>
<tr><td data-label="Test">Ten captures of 7 protocols on the probe, decoded by <code>sigrok-cli</code> (UART ×3, WS2812, CAN ×2, DMX and NEC replayed, 1-Wire and DALI push-pull copies)</td><td data-label="Result">{t("board-captures", "Same decode as the project’s own copy of each decoder. 1,615 of 1,616 edges within one sample of the model. The first WS2812 capture missed the datasheet windows, and the firmware was retimed. The recapture is inside them, but its 1-bit low time is under the WS2812B V5 minimum. The shipped 600 ns program’s waveform was timed on the board on 14 December, inside the V5 windows, with no LED attached.")} <a href="{REPO}/tree/main/test/board/2026-12-09-capture-ws2812">Recapture</a> · <a href="{REPO}/tree/main/test/board/2026-12-14-lab/swap3">Live-reload run</a> · {run("board-capture-run", "sigrok run")}</td></tr>
<tr><td data-label="Test">Sound-card mode: a full song played from the board, recorded on the probe</td><td data-label="Result">{t("board-dac", "0.98 correlation with the stream sent")}</td></tr>
</tbody></table></div></details>
<details class="blind-rules"><summary>Every failed run, and what the board found</summary><p>Each board run keeps its raw captures and its verdict. Of the {t("witness-folders")} runs on 9–10 December, {t("witness-recorded-fail")} record a FAIL, and all are published: the WS2812 capture above; an earlier run that failed on a host-tool bug since fixed; a set of controls broken on purpose, which showed that the edge-against-model check misses a clock-divider error that the datasheet windows catch ({source("test/board/2026-12-09-controls-broken/README.md", "controls")}); and the XIAO-to-Chronium UART run with stray bytes at 1,562,500 Bd ({source("test/board/2026-12-09-xiao-uart-hw-reverse/README.md", "reverse")}). {source("test/board/README.md", "Board runs")}</p>
<p>On 11 December, an RP2040 running Raspberry Pi’s debugprobe firmware sent UART data to the FPGA. The {source("test/board/2026-12-11-uart-debugprobe.ANALYSIS.md", "first run failed")}. In the paced rerun, {source("test/board/2026-12-11-uart-debugprobe-paced-57870/README.md", "57,870 Bd passed")} and {source("test/board/2026-12-11-uart-debugprobe-paced-115741/README.md", "115,741 Bd failed")} when the host link dropped.</p>
<p><b>Later note, 21 December.</b> The stray bytes at 1,562,500 Bd were most likely short glitches on the receive pin, which had no pull-up. That is an inference from simulation, because nobody captured the pin. I rate receive at 231,481 Bd, clean from two senders. At 1,562,500 Bd the data was correct, not clean. {source("docs/uart-rx-limits.md", "Receive limits")}</p>
<p>{t("board-finding", "The board found three bugs in the host tool and one firmware timing fault (WS2812), all fixed, with no confirmed chip fault.")} <a href="{REPO}/commit/3da348f2">Glitch-test fix</a> · {fix.replace(">fix<", ">Exit fix<")} · <a href="{REPO}/tree/4777d9f1/docs/board-capture-2026-12-09">Captures</a></p></details>'''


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
    def tile(name, progs):
        assert all(p in carry or p in flagged for p in progs), progs
        yes, no = [p for p in progs if p in carry], [p for p in progs if p in flagged]
        return (f'<li class="iv-t{"" if yes else " gs-no"}"><b>{name}</b>'
                + (f'<span class="iv-r s-pass">Fixed<i class="fx-mk" aria-hidden="true"></i></span><span class="iv-i">{code(yes)}</span>' if yes else "")
                + (f'<span class="gs-f">Flagged by the timing tool</span><span class="iv-i">{code(no)}</span>' if no else "") + '</li>')
    assert int(N["timing-flagged"]) == len(flagged)
    return (f'<p>Think of two copies of a program sending different messages. If their pin changes can only land on the same ticks, whatever the messages are, the program has the guarantee. '
            f'{len(carry)} of my {len(carry) + len(flagged)} programs that drive pins have it.</p>'
            f'<p>The timing tool flags the other {len(flagged)} and names each line. In most, the data, a length or another device sets the timing. A flag alone doesn’t show that an edge moved. '
            f'The tool itself is tested, not proved. {source("docs/timing-table.md", "Every program, with the reason")}</p>'
            '<p class="grid-note">My programs for the nine competition protocols:</p>'
            '<figure class="fx gs"><ol class="iv-c">' + "".join(tile(*r) for r in named) + '</ol></figure>'
            f'<p>The guarantee compares two runs with the same host and the same outside signals. {escape(CLAIM_HOST)}</p>'
            f'<p>Receive-only programs drive no pin and are not in this count. CAN and USB insert stuffing bits, so their length follows the data. '
            f'An Ethernet frame can be any length.</p>'
            f'<p>For four more programs (JTAG, SWD and the two Ethernet transmitters), timing depends on a length or read/write word but not on the rest of the data: '
            f'with that word fixed, changing the rest moves no pin change. They are not part of the {len(carry)}. {source("formal/header-class/RESULTS.md", "Both runs, including the first, which did not pass")}</p>'
            f'<details><summary>All {len(carry)} programs that carry the guarantee, and the {len(flagged)} that are flagged</summary>'
            f'<p><b>Carry it ({len(carry)}):</b> {code(carry)}.</p><p><b>Flagged ({len(flagged)}):</b> {code(flagged)}.</p></details>')


def the_chip():
    """The chip at a glance (moved here from the write-up's opening, judge panel round 2)."""
    rows = [("Process and size", f"IHP 130 nm (SG13CMOS5L), Tiny Tapeout {t('tile')}"),
            ("Inside", "3 programmable engines, 16-bit instructions, 512 words of program memory each"),
            ("Clock", f"{t('run-clock')} design clock, and the firmware assumes it. The slowest path has {t('sdc-50-worst')} to spare, its worst setup slack. <a href=\"#limits\">Faster clocks</a>"),
            ("Status", "layout passes Tiny Tapeout's flow checks; the same RTL runs on a Basys 3 FPGA board")]
    return ('<div class="tw"><table class="stack"><tbody>' + "".join(f'<tr><th scope="row">{a}</th><td data-label="{a}">{b}</td></tr>' for a, b in rows)
            + '</tbody></table></div>')


def verification_page(render):
    # The page's one scroll moment: the evidence ladder, a rung a screen. The static ladder is its fallback.
    hook = scrolly("ladder", '<figure class="hook"><img src="figures/wu-ladder.svg" width="800" height="200" alt="Five steps left to right: model, RTL, '
                   'gates, layout and board, each checked against the one before">'
                   '</figure>' + phone_flow(LADDER, "ladder"))
    hook += '<p class="judges-link"><a href="writeup.html#check-it-yourself">Run six checks yourself</a></p>'
    return doc("Verification", "How do I know the chip does what I say? Each step is checked against the one before, from a model of the manual to the layout. An FPGA board then ran the design against the model. No chip has been made yet.", hook,
               [("evidence", "What each check shows"), ("guarantee", "Which programs carry the guarantee"), ("on-the-board", "On the FPGA board"), ("the-chip", "The chip"), ("limits", "Limits")],
            chapter("evidence", "What each check shows", evidence_table())
            + chapter("guarantee", "Which programs carry the guarantee", guarantee_split())
            + chapter("on-the-board", "On the FPGA board", on_the_board())
            + chapter("the-chip", "The chip", the_chip())
            + chapter("limits", "Limits", verification_limits()), next_page("results.html", "protocol results"))


# ---------------------------------------------------------------- results

def rev_source(rev_key, path, label):
    """A source link pinned to a branch commit that is not yet on the lock (marked in sitenums)."""
    return f'<a href="{REPO}/blob/{N[rev_key]}/{path}">{escape(label)}</a>'


PIX = '<svg class="pix-icon" viewBox="0 0 16 16" width="48" height="48" shape-rendering="crispEdges" aria-hidden="true"><path fill="currentColor" d="{}"/></svg>'
# 16 by 16 pixel icons: a sealed box, lines of a program, a square wave under a lens, a tick.
BLIND_ICONS = ["M2 5h12v9h-12zM3 6v7h10v-7zM1 2h14v3h-14zM2 3v1h12v-1zM6 8h4v1h-4z",
               "M2 2h12v12h-12zM3 3v10h10v-10zM4 5h4v1h-4zM6 7h5v1h-5zM6 9h3v1h-3zM4 11h5v1h-5z",
               "M1 10h3v-6h4v6h3v-6h4v1h-3v6h-5v-6h-2v6h-5zM1 13h14v1h-14z",
               "M2 7h2v4h-2zM4 9h2v4h-2zM6 9h2v4h-2zM8 7h2v4h-2zM10 5h2v4h-2zM12 3h2v4h-2z"]


def blind_steps():
    """How a Round 5 attempt runs, as four cards: very short text; the earlier rounds’ rules are in their own section."""
    cards = [("A fresh start", "A new agent gets the manual, the tools and a task sheet. None of my program files."),
             ("It writes a program", "One transmitter, for one sigrok decoder, in Chronium’s assembly."),
             ("Four checks", "The model runs it, sigrok reads its pins, limits are checked, and the simulated hardware reruns it."),
             (f"{t('round5')} pass", "Only first submissions count, and the host can’t help.")]
    for _, say in cards:
        assert len(say.split()) <= 18, say
    return ('<ol class="blind-steps">' + "".join(
        f'<li>{PIX.format(icon)}<span class="lab">Step {i + 1}</span><h3>{head}</h3><p>{say}</p></li>'
        for i, ((head, say), icon) in enumerate(zip(cards, BLIND_ICONS))) + '</ol>')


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
    ("engines", "Engines", None, "Engines", "Three identical engines. Each runs its own program, and all three share the pins. The outlines are approximate: squares where one engine owns 40% of the cell area.", "engines"),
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


def chip_mini():
    """The front page's small 3D layout under the video (owner, 21 Dec): the write-up's chip3d.js view in the pixel look
    with no layer buttons, just drag to turn it. The pixel render is the still until three.js loads (and stays under
    reduced motion, Save-Data or no WebGL2). One #chip3d per page: the front page has no other."""
    colours = " ".join(f"{k}:{v}" for k, v in CHIP3D_COLOURS.items())
    still = ('<img class="chip3d-still" src="media/render/pemu-v5-pixel-exploded-hero-1280.png" width="1280" height="720" '
             'loading="lazy" decoding="async" alt="Pixel-art render of the signed-off layout, drawn from the GDS: metal layers '
             'lifted above the cells and the four memory blocks.">')
    loader = ('<script>(function(){var f=document.getElementById("chip3d"),go=function(){var s=document.createElement("script");'
              's.src="chip3d.js";document.head.appendChild(s)};if(!("IntersectionObserver"in window))return go();'
              'var o=new IntersectionObserver(function(e){if(e.some(function(x){return x.isIntersecting})){o.disconnect();go()}},'
              '{rootMargin:"600px"});o.observe(f)})()</script>')
    return (f'<div class="chip3d wv-chip" id="chip3d" data-look="pixel" data-src="{CHIP3D}" data-three="vendor/three-chip.min.js" '
            f'data-palette="{CHIP3D_PALETTE}" data-colours="{colours}" data-canvas-label="Chronium’s whole layout, drawn from its GDS file, layers lifted apart. Drag or use the arrow keys to turn it.">'
            f'<div class="chip3d-stage">{still}</div>'
            '<p class="wv-chip-cap">The signed-off layout, drawn from the GDS. Drag to turn it. <a href="tour.html">Take the tour →</a></p></div>'
            f'{loader}')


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
    """The write-up's nine-protocol tiles on the site, as cards like Every round: one pixel square per start in the 14 Dec
    matrix, in order, each opening its witness (or the log, where none was written). The markdown (and PDF) keep figures/wu-nine-real.svg, drawn from the same data."""
    from bench import SHORT, build, nine_protocols, pixel_mark, run_link
    rows, runs, _ = build()
    tiles = nine_protocols(rows)
    assert sum(len(r["runs"]) for tl in tiles for r in tl["rows"]) == len(runs), "every matrix start belongs to one protocol"
    word = {"pass": "Pass", "fail": "FAIL", "fault": "Harness fault"}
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
    # GPT site review, 16 Dec: the squares are the matrix starts (23 runs of record and 3 with no witness), not the day's
    # 26 runs of record, which include 3 evening runs outside the matrix. The key says so and gives the day's tally.
    assert sum(1 for r in runs if r["folder"]) == int(N["lab14-record-matrix"]) and sum(1 for r in runs if not r["folder"]) == int(N["lab14-nowitness"])
    # The squares add up in front of the reader: each colour with a record, plus the evening runs, is the day's tally.
    n_pass, n_fail = (sum(1 for r in runs if r["kind"] == k) for k in ("pass", "fail"))
    n_fault = sum(1 for r in runs if r["kind"] == "fault" and r["folder"])
    assert all(r["folder"] for r in runs if r["kind"] != "fault"), "only harness faults lack a record"
    eve_pass, eve_fail = int(N["lab14-record-pass"]) - n_pass, int(N["lab14-record-fail"]) - n_fail - n_fault
    assert min(eve_pass, eve_fail) >= 0 and eve_pass + eve_fail == int(N["lab14-record-evening"]), "evening runs"
    lab_index = f"{REPO}/blob/{REV}/test/board/2026-12-14-lab/README.md#evening-runs-outside-the-matrix"
    return (f'<div class="nine-cards"><p class="nine-head pix">{real} protocols met a real device</p>'
            f'<ol class="rounds nine">{"".join(cards)}</ol>'
            f'<p class="rounds-sum nine-key">{key}<span>Each square is one test start on 14 December. The day’s score, with {t("lab14-record-evening")} <a href="{lab_index}">evening runs</a> added:<br>'
            f'{t("lab14-record-pass")} PASS = {n_pass} green + {eve_pass} evening.<br>'
            f'{t("lab14-record-fail")} FAIL = {n_fail} pink + {n_fault} orange + {eve_fail} evening.<br>'
            f'The other {t("lab14-nowitness")} orange starts broke before recording anything, so they don’t count.</span></p></div>')


def rounds():
    """Every round as one small card, in order: its counted passes, what was different, the public randomness
    round that seeded its judge, and its record. Round 6, the board run, is the last card and is not in the sum."""
    cards = [("Test 1", "9 of 10", "Ten decoders drawn at random. SWIM was not judged.", "34613812", source("stranger/README.md", "Record")),
             ("Test 2", N["draw2-model"], "Ten more, drawn from the rest of the pool.", "34621612", source("stranger/README.md#results-of-test-2", "Record")),
             ("The sweep", N["sweep-strict"], "28 of the 30 not yet drawn. Five more passed but broke a rule.", "34625212", source("stranger/SWEEP-RESULTS.md", "Record")),
             ("Round 3", N["round3"], "The 18 shipped protocols and Z80, rewritten with the project’s programs withheld.", N["round3-drand"], rev_source("round3-rev", "stranger/ROUND3-RESULTS.md", "Record")),
             ("Round 4", N["round4"], "Second attempts, by fresh agents, at the 8 still without a counted pass.", N["round4-drand"], source("stranger/ROUND4-RESULTS.md", "Record"))]
    counted = [int(big.split()[0]) for _, big, *_ in cards]
    # Round 5 leads (owner, 16 Dec): the headline blind test, a separate result that is never in the sum of the earlier
    # rounds. Seed: stranger/ROUND5-RESULTS.md, "seed stored".
    head = [("Round 5", N["round5"], "All 68 decoders, with no decoder source, no judge and none of my program files.", "34729012",
             source("stranger/ROUND5-RESULTS.md", "Record")),
            ("Invented, Claude", N["invented-claude"], "Protocols invented after the design froze. Three more needed host help.", "34844512",
             source("stranger/INVENTED-RESULTS.md", "Record")),
            ("Invented, GPT", N["invented-gpt"], "The same 30 protocols. The other seven needed host help.", "34844512",
             source("stranger/INVENTED-RESULTS.md", "Record")),
            ("Two-way, invented", N["duplex"], "Both ends of TALLYHOP, a new protocol with a reply deadline.", "35005612",
             source("stranger/DUPLEX-RESULTS.md", "Record")),
            ("PIO-like subset", N["pio-plain"], f'I counted passes without host help. {N["pio-help"]} needed help and none failed.', N["pio-drand"],
             source("stranger/ABLATION-PIO-RESULTS.md", "Record")),
            ("GPT wrote the tasks", N["indep"], "GPT programmers passed on the model and RTL. The protocols were slow and simple.", N["indep-drand"],
             source("stranger/INDEP-RESULTS.md", "Record")),
            ("Receivers", f'{N["receive-pass"]} of {N["receive-drawn"]}', "Reading a protocol instead of sending it. Eight decoders, drawn at random.", "34731412",
             source("stranger/RECEIVE-RESULTS.md", "Record")),
            ("Receivers, GPT", N["xvendor-b"], f'Counting name lookups as help gives {N["xvendor-b-literal"].split()[0]}, or {N["xvendor-b-literal-rc6"].split()[0]} with one test voided.', "34834612",
             source("stranger/XVENDOR-RESULTS.md", "Record"))]
    # Rounds 6, 7c, 7d and 8 reran earlier attempts on a board: they add no decoder to the count. Round 6 had one judge of two;
    # 7c and 7d had both (docs/lab-2026-12-14.md, "Blind transmitters").
    lab = f"{REPO}/blob/{REV}/docs/lab-2026-12-14.md"
    board = [("Round 6", N["round6"], "The same attempts on an FPGA board’s pins. The second judge never ran.", None,
              f'<a href="{REPO}/blob/main/stranger/ROUND6-BOARD-RESULTS.md">Record</a>'),
             ("Round 7c", N["round7c"], "The same 37 on the board, both judges. The first complete run, which stands.", "both",
              f'<a href="{lab}#round-7c">Record</a>'),
             ("Round 7d", N["round7d"], f"A partial rerun after a wiring fix: {N['round7d-ran']} run, i2c and wiegand not.", "both",
              f'<a href="{lab}#round-7d">Record</a>'),
             ("Round 8", N["round8"], "The same 37 on the board, fed from packet RAM by DMA.", "both",
              f'<a href="{REPO}/blob/main/stranger/ROUND6B-RESULTS.md">Record</a>')]
    assert sum(counted) == int(N["blind-counted"].split()[0]), counted          # 9 + 10 + 22 + 19 + 7 = 67
    for _, _, say, _, _ in head + cards + board:
        assert len(say.split()) <= 14, say
    badge = lambda drand: ('<span class="rc-badge" title="The stand-in and sigrok-cli 0.7.2 on GitHub">both judges</span>' if drand == "both"
                           else f'<span class="rc-badge" title="The public drand beacon round that seeded the judge">drand {drand}</span>' if drand
                           else '<span class="rc-badge" title="One judge of the two the rules require">one judge of two</span>')
    group = lambda items: '<ol class="rounds">' + "".join(
        f'<li><span class="lab">{name}</span><b class="big">{big}</b><p>{say}</p><p class="rc-foot">{badge(drand)}{link}</p></li>'
        for name, big, say, drand, link in items) + '</ol>'
    total = " + ".join(str(n) for n in counted)
    return (f'<h3 id="main-rounds">The main tests</h3>'
            '<p class="grid-note">The drand number on a card is the round of a public randomness beacon that seeded its judge.</p>'
            f'{group(head)}'
            f'<p class="grid-note">TALLYHOP is one protocol and four programs, in simulation, with no gate-level run. Its reply window, {N["duplex-window"]}, spans thousands of clocks. '
            'The test never sent a bad request or reply, and my agents wrote its test devices. '
            f'{source("stranger/DUPLEX-RESULTS.md#what-this-does-and-does-not-show", "What it does not show")}</p>'
            f'<p class="grid-note">I tested Chronium’s model and RTL with {N["pio-words"]} words per engine on the same slow, small protocols as in '
            f'{source("stranger/ABLATION-RESULTS.md", "the test with features switched off")}. '
            f'{N["pio-fit"]} submissions would fit the {N["pio-imem"]} words shared by a real PIO block. '
            '<a href="writeup.html#extras">What the extra room buys</a></p>'
            f'<p class="grid-note">Without seeing Chronium or its manual, GPT wrote {N["indep"].split()[-1]} new protocols, the hidden tests and the judge. '
            'I used GPT programmers too, so this round can’t tell us whether Claude programmers would pass GPT’s tasks.</p>'
            f'<h3 id="earlier-rounds">Earlier rounds, open book</h3>{group(cards)}'
            f'<p class="rounds-sum">{total} = {t("blind-counted")} counted. ir_irmp, the 68th target, passed in a follow-up and is not counted.</p>'
            f'<h3 id="board-rounds">The earlier programs, on the FPGA board</h3>'
            '<p class="grid-note">A board pass needs two judges to read the recording. They are the stand-in, which runs sigrok’s decoders locally, and sigrok-cli 0.7.2 on GitHub.</p>'
            f'{group(board)}'
            '<p class="rounds-sum">These reran earlier attempts, so they add nothing to the counts above.</p>')


def results_page():
    rules = f'''<span id="how-the-draw-worked"></span><p>{escape(COUNT_DECODERS)} In these earlier open-book rounds, each attempt gave one decoder to one fresh AI agent. The agent had the manual, the example programs, the assembler, the reference model, the judge and the decoder’s source. It had no project history and no program for its protocol. It could run the judge. {source("stranger/README.md", "Rules and transcripts")} · {source("stranger/SWEEP.md", "The catalogue")}</p>
<p>The host could load firmware and supply data. The firmware had to do the protocol work. Two counted passes used host help. For morse, the host looks up the dot-dash table. For usb_power_delivery, the host computes the CRC-32.</p>
<p>A decoder counts only if every judge passed it and the attempt broke no rule. {t("round3-strict")} counted at the first attempt. {t("blind-second")} more counted at a second attempt, by a fresh agent, in Round 4. Total: {t("blind-counted")}. The counting rules were fixed before Round 3 and applied to all rounds. Five passes in the sweep broke an access rule and are not counted, which is why the sweep’s raw total after Round 3 was {t("round3-raw")}. Test 1’s nine counted passes were written for an earlier manual and pass unchanged on this chip’s model. The sweep’s attempts were committed after its seed was published. Rounds 3 and 4 committed theirs before. {source("stranger/SWEEP-RESULTS.md", "Sweep results")}</p>
<p>Two further judges, private container replays of sigrok-cli, were declared in advance for Rounds 3 and 4. They ran on 10 December: {t("judge-replays")}. {source("stranger/REPLAYS-RESULTS.md", "Replay results")}</p>
<p><b>ir_irmp, the 68th target: passed in a follow-up, not counted.</b> In Round 4 <code>ir_irmp</code> was not judged by sigrok-cli because of a fault in the project’s own workflow step, <a href="{REPO}/commit/{N["irmp-fix-rev"]}">since fixed</a>. Under the rules it is not counted. The follow-up {run("irmp-run", "run")} judged the same attempt with the same seed. sigrok-cli 0.7.2 with libirmp gave 8 of 8 frames identical to the project’s own copy of the decoder. It is graded pass with host help, because the host forms NEC’s inverted command byte, and it declares a 2 MHz chip clock. {source("stranger/ROUND4-RESULTS.md", "Round 4 results")}</p>'''
    round3 = f'''<p>Round 3 gave the 18 protocols the project already ships, plus Z80, to fresh agents in isolated sandboxes, with the project’s own programs for each protocol withheld. The rules and a prediction were published before any agent ran, and a public drand beacon (round {t("round3-drand")}) seeded the judge. Result: {t("round3")} pass every public judge, and no attempt broke a rule. {rev_source("round3-rev", "stranger/ROUND3-RESULTS.md", "Round 3 results")} · {run("round3-run", "sigrok run")}</p>
'''
    round4 = f'''<p>Round 4 gave the 8 decoders still without a strict pass (five whose earlier pass broke an access rule, SWIM and RC-5 after faults in the test rig, and ir_irmp, never attempted) to fresh agents under Round 3’s isolation. The rules were published before any agent ran, and a public drand beacon (round {t("round4-drand")}) seeded the judge. Result: {t("round4")} pass sigrok-cli (jitter, pjdl, st7735, cjtag, qi, swim, ir_rc5), with no rule broken; the eighth is ir_irmp, <a href="#how-it-works">the follow-up</a>. {source("stranger/ROUND4.md", "Round 4 rules")} · {source("stranger/ROUND4-RESULTS.md", "Round 4 results")} · {run("round4-run", "sigrok run")}</p>
'''
    r6 = f"{REPO}/blob/main/stranger/ROUND6-BOARD-RESULTS.md"
    round6 = f'''<p>Round 6 ran the earlier attempts, unchanged, on an FPGA board. A logic analyser recorded the real pins, and the same decoders judged the recording. Of the 68 attempts, 37 could be captured with four channels and no answering device. The rules and a prediction were <a href="{REPO}/blob/{N["round6-prereg-rev"]}/stranger/ROUND6-BOARD.md">published before the run</a>.</p>
<p>Result: {t("round6")} decode, by one judge of two. That judge is the stand-in, which runs sigrok’s decoders locally. {t("round6-fail")} failed and {t("round6-harness")} were harness faults, where the test rig failed. The rules need two judges for a PASS, and the second, sigrok-cli on GitHub, never ran. So the {t("round6", "19")} is a one-judge count.</p>
<p>The prediction was {t("round6-predicted-pass")} passes and {t("round6-predicted-fail")} FAILs. Five of the {t("round6-predicted-fail")} failed as predicted. The sixth, ook, became a harness fault. The other {t("round6-unexpected")} failures were not predicted.</p>
<p>Each read from the board took {t("round6-link-ms")} on the host. The prediction had modelled 1 ms. Programs that wait on the host ran out of data mid-frame. The captures show this cause for {t("round6-shown")} of the {t("round6-unexpected")} unexpected failures. It is not proven for the other 3. The run’s manifest also misnames the folders of {t("round6-misnamed")} retried attempts. Round 6 adds nothing to the {t("blind-counted")}. <a href="{r6}">Round 6 results</a></p>
'''
    lab = f"{REPO}/blob/{REV}/docs/lab-2026-12-14.md"
    round7 = f'''<p>On 14 December the same 37 attempts ran on the board again, with a 1 ms host read in place of 16 ms. Both judges ran: the stand-in and sigrok-cli 0.7.2 on GitHub.</p>
<p>Round 7c was the first complete run, so its result is the one that stands: {t("round7c")} passed. New targets: {t("round7c-new")}. Seven unexpected failures came from a wiring error. The bench instructions left out the input grounds, so a reset strap read high. Harness faults: counter, spdif and stepper_motor. {run("round7c-run", "Judge run")}</p>
<p>Round 7d was a partial rerun with the inputs grounded. It ran {t("round7d-ran")} attempts; i2c and wiegand passed in 7c and were not rerun. Result: {t("round7d")}. New targets: {t("round7d-new")}. All seven that failed unexpectedly in 7c passed. The six FAILs matched the published prediction: the host could not write data fast enough. Harness faults: counter and stepper_motor. {run("round7d-run", "Judge run")}</p>
<p>The 26 new targets include ir_irmp, which the model score leaves out. It passed in both rounds. No pass from an earlier round counts towards a later one. <a href="{lab}#blind-transmitters">Lab record, attempt by attempt</a></p>
'''
    fail = f'''<span id="verdicts"></span><span id="why-two-fail"></span><p>The counts above come from a Python model of the chip. All 68 attempts were then rerun on the RTL, the chip’s design in Verilog, with every host access sent over the SPI pins. {t("rtl-all68")} decode. That count covers the earlier rounds’ attempts and is a separate result from Round 5’s {t("round5")}. The RTL equals the model on every clock in all 68. {run("rtl-all68-run", "RTL run")} · {source("stranger/RTL-SPI-ALL.md", "Rules of the rerun")}</p>
<p>Three do not decode on the RTL. The FlexRay attempt and test 1’s LFAST attempt need a host word every {t("flexray-clocks")} to 160 clocks, and an SPI write takes {t("spi-write-clocks")}, so the FIFO empties mid-frame. A later LFAST attempt that makes no host reads passes on the RTL. dcf77 declares a 10 kHz chip clock, and at that clock the SPI host’s timing makes it miss the first minute marker. {source("docs/blind-controls.md", "Method")} · {source("test/stranger_slowhost.py", "Host-rate experiment")} · {source("stranger/README.md#grades", "Per-decoder grades")}</p>'''
    maple_text = '''<p>Maple uses two wires: each in turn carries a bit while the other says when to read it. A frame ends with the exclusive-or (XOR) of its bytes. The chip has no XOR instruction, so the agent set the CRC polynomial to x⁸ + 1: shifting the bytes through the checksum unit then computes their XOR.</p>'''
    maple_after = f'''<p>The decoder recovered 24 of 24 payload bytes across six frames with no warnings. The functional gate-level trace matched the RTL for all {t("gl-clocks")} clocks. {source("stranger/results-rule8/test2/maple_bus.rtl.json", "RTL result")} · {source("stranger/maple_bus/NOTES.md", "The agent’s notes")}</p>'''
    under = (f'<p class="grid-note">The 68 are {t("blind-split")}. {t("blind-new")} were new to the chip; {t("blind-shipped")} are protocols it already ships, '
             f'rewritten in Round 3 with the chip’s own programs for them withheld. Each trace is a decoder’s pins in its judged run on the reference model. '
             f'Passing sigrok is not the timing guarantee. {escape(THEOREM)} <a href="verification.html#guarantee">Which ones</a> · <a href="writeup.html#limits">What it leaves out</a>. <a href="{REPO}/blob/main/docs/site/results_trace.py">How the traces were recorded</a></p>')
    summary = f"""<p class="grid-note"><b>The table below is not Round 5.</b> It covers earlier, easier rounds, where agents could read sigrok’s code.</p>
<div class="tw decoder-summary"><table>
<caption>Earlier open-book rounds: transmitters decoded by sigrok</caption>
<thead><tr><th scope="col">Test</th><th scope="col">New targets</th><th scope="col">All targets</th></tr></thead>
<tbody>
<tr><th scope="row"><a href="#how-the-draw-worked">Python model</a></th><td>{t("blind-new-pass")}</td><td>{t("blind-counted")}</td></tr>
<tr><th scope="row"><a href="#draws-on-the-chip">RTL over SPI, earlier rounds</a></th><td>{t("rtl-new-decoded")}</td><td>{t("rtl-all68")}</td></tr>
<tr><th scope="row"><a href="#round-7">FPGA, Round 7c, both judges</a></th><td>{t("round7c-new")}</td><td>{t("round7c")}</td></tr>
<tr><th scope="row"><a href="#round-7">FPGA, Round 7d rerun, {t("round7d-ran")} run</a></th><td>{t("round7d-new")}</td><td>{t("round7d")}</td></tr>
<tr><th scope="row"><a href="#round-6">FPGA, Round 6, one judge</a></th><td>{t("round6-new")}</td><td>{t("round6")}</td></tr>
</tbody></table></div>
<p class="grid-note">In these earlier rounds, agents wrote a transmitter for each of 50 new targets and rewrote 18 existing ones. They could read the sigrok decoder source and run the judge. The RTL row’s {t("rtl-all68")} counts those attempts. It is a separate result from Round 5’s {t("round5")}.</p>
<p class="grid-note">Real devices on the Basys 3: <a href="bench.html">the 14 December test matrix</a>, with every run published.</p>
<p class="grid-note">The model count includes retries. The host used SPI in the Verilog (RTL) rerun. The RTL count includes <code>ir_irmp</code>, a follow-up excluded from the model score. Of the new targets, {t('rtl-new-pass')} passed both. On the FPGA only the stand-in judged Round 6; both judges ran in Rounds 7c and 7d. The 26 new FPGA targets include <code>ir_irmp</code>.</p>"""
    # Owner OK, 20 Dec: the two blind tests lead; the earlier open-book rounds keep every table, figure and fold, below them.
    lead = ("Could Chronium run a protocol it had no program for? I gave fresh AI agents the manual and the tools, then tested what they wrote. "
            "Everything here ran in simulation, except <a href=\"#board-rounds\">the reruns on an FPGA board</a>.")
    earlier = (summary.replace('<p class="grid-note"><b>The table below is not Round 5.</b> It covers earlier, easier rounds, where agents could read sigrok’s code.</p>',
                               '<p class="grid-note">These rounds came first and were easier: agents could read sigrok’s code and run the judge.</p>')
               + signatures() + under + f'<details class="blind-rules"><summary>The rules, the counting and the exceptions</summary>{rules}</details>')
    assert "not Round 5" not in earlier
    return doc("Protocol results", lead, "",
               [("round-5", "All 68 of sigrok’s decoders"), ("invented", "30 invented protocols"), ("how-it-works", "How the tests work"), ("rounds", "Every round"),
                ("open-book", "The earlier open-book rounds"), ("draws-on-the-chip", "The same attempts on the RTL"), ("maple-bus", "Worked example: Maple Bus")],
            chapter("round-5", "All 68 of sigrok’s decoders",
                    '<p>sigrok is an open-source toolkit that reads recorded signals. Each agent wrote a program to send one signal, and sigrok had to read it back.</p>'
                    + round5_grid("Green passed. Pink failed in hardware simulation. Orange needed help from the host.")
                    + f'<p class="grid-note"><b>Follow-up, 21 December.</b> The SPI and Wiegand programs failed because the two test benches started the pins at different levels. '
                    f'With the same reset strap on both benches, both programs pass. Round 5 still counts {t("round5")}. '
                    f'{source("stranger/ROUND5-STRAP-FOLLOWUP-RESULTS.md", "Follow-up")}</p>')
            + chapter("invented", "30 invented protocols",
                    '<p>Could the agents have remembered those 68? To find out, Claude agents invented new protocols after I froze the design. A public draw picked 30. '
                    'A fresh Claude agent and a fresh GPT agent tried each one.</p>'
                    + invented_grid("Every attempt gave the right messages. Orange means the host built a lookup table for the program. "
                                   f"All {N['invented-gl'].split()[0]} also passed on the layout’s simulated gates, with cell delays only. Some names repeat because the inventors worked separately."))
            + chapter("how-it-works", "How the tests work",
                    '<p class="grid-note">These are the steps of Round 5, the test of all 68 decoders at the top of this page. ' + source("stranger/ROUND5-PREREG.md", "Round 5 rules") + ' · '
                    + source("stranger/INVENTED-PREREG.md", "Rules for the invented protocols") + '</p>' + blind_steps())
            + chapter("rounds", "Every round", rounds()
                      + '<details class="blind-rules"><summary>Rounds 3, 4, 6 and 7 in full</summary>'
                      + f'<h3 id="round-3">Round 3</h3>{round3}<h3 id="round-4">Round 4</h3>{round4}<h3 id="round-6">Round 6 on the FPGA</h3>{round6}<h3 id="round-7">Rounds 7c and 7d on the FPGA</h3>{round7}</details>')
            + chapter("open-book", "The earlier open-book rounds", earlier)
            + chapter("draws-on-the-chip", "The same attempts on the RTL", fail)
            + chapter("maple-bus", "Worked example: Maple Bus", maple_text + maple() + maple_after), next_page("demos.html", "demos"))


# ---------------------------------------------------------------- demos

def quadrant(anchor, name, line, visual, more, href):
    return (f'<article class="quad" id="{anchor}"><header><h2>{name}</h2><a class="more" href="{href}">{more}</a></header>'
            f'<p>{line}</p><div class="vis">{visual}</div></article>')


# "Load a new program": the program files the block runs, read unchanged from the repo at build time.
LOAD_FROM = {"uart": "example_uart", "squish": "inv-squish/handins/squish-tx-claude", "ordinal": "f10b-inv-gpt"}
LOAD_FILE = {"uart": "sw/programs/uart_tx.pasm", "squish": "stranger/inv-squish/handins/squish-tx-claude/squish_tx.pasm", "ordinal": "stranger/f10b-inv-gpt/ordinal.pasm"}
LOAD_CARDS = {"uart": ("UART", "The familiar one, from Chronium’s library", "One wire. Each slice of time is one bit."),
              "squish": ("SQUISH", "I invented it. A Claude agent wrote the program", "One wire flips each symbol. Longer means 1, shorter means 0."),
              "ordinal": ("ORDINAL-4", "Invented. Program by a GPT agent", "Four wires flip once each. The order they flip in is the message.")}


def load_programs():
    root = Path(__file__).resolve().parents[2]
    return {k: {"title": LOAD_CARDS[k][0], "source": (root / f).read_text()} for k, f in LOAD_FILE.items()}


def load_block():
    """Owner, 20 Dec: let visitors type a message and watch an invented protocol send it. load.js runs the files above on
    the playground's chip model; load_check.py compares it with the Python model and shows the check can fail."""
    card = lambda k: (f'<button type="button" class="load-card" data-load="{k}" aria-pressed="false" disabled><b>{LOAD_CARDS[k][0]}</b>'
                      f'<span class="load-kind">{LOAD_CARDS[k][1]}</span><span class="load-mini" id="load-mini-{k}"></span><span>{LOAD_CARDS[k][2]}</span></button>')
    data = json.dumps(load_programs(), ensure_ascii=False).replace("</", "<\\/").replace("<!--", "<\\!--")
    return ('<section class="load" id="load-program" aria-labelledby="load-h"><h2 id="load-h">Load a new program</h2>'
            '<p class="load-lead">Two of these protocols were invented after the chip’s design was frozen. Pick one and send a message: the chip stays the same and the program changes.</p>'
            f'<div class="load-cards" role="group" aria-label="Program">{"".join(card(k) for k in LOAD_CARDS)}</div>'
            '<p class="pf-js">This block runs the chip model in your browser, so it needs JavaScript. '
            f'The programs it loads: {", ".join(source(f, LOAD_CARDS[k][0]) for k, f in LOAD_FILE.items())}.</p>'
            '<div id="load-live" hidden>'
            '<form class="load-form" id="load-form"><label for="load-text">Your message</label>'
            '<input id="load-text" type="text" value="HELLO" maxlength="8" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false">'
            '<button type="submit" class="load-send" id="load-send">Send</button><p id="load-note" role="status" hidden>Plain letters, digits and symbols only.</p></form>'
            '<div class="load-stage"><div class="load-chip"><div id="load-mem"></div><span class="load-lab">Same chip, running</span>'
            '<span class="load-name" id="load-name"></span><p id="load-fill"></p></div>'
            '<div class="load-wires"><p class="load-now" id="load-now"></p><p class="load-say" id="load-say"></p><div id="load-zoom"></div>'
            '<span class="load-lab">The whole message</span><div id="load-all"></div></div></div>'
            '<div class="load-foot"><span class="load-lab">Receiver has</span><div class="load-out"><div class="load-tiles" id="load-tiles"></div>'
            '<span class="load-result" id="load-result" role="status"></span></div></div>'
            '<p class="load-time" id="load-time"></p>'
            '<details><summary>What runs here</summary>'
            f'<p>The browser runs the chip model on three program files, unchanged: {", ".join(source(f, LOAD_CARDS[k][0]) for k, f in LOAD_FILE.items())}. The wires are its output, slowed down.</p>'
            '<p>The computer hands over your characters and, for the invented two, how many there are; ORDINAL-4 takes them packed in pairs. '
            'Each program makes the edges, the timing, the start and end, and ORDINAL-4’s checksum.</p>'
            '<p>ORDINAL-4 messages begin with a tag, so your opening character goes there. The receiver follows the written rules for '
            f'{source("stranger/inv-squish/SPEC.md", "SQUISH")} and {source("stranger/inv/f10b/SPEC.md", "ORDINAL-4")}, and sees the wires alone. '
            f'How they did in the tests: {source("stranger/SQUISH-RESULTS.md", "SQUISH")}, {source("stranger/INVENTED-RESULTS.md", "ORDINAL-4")}.</p></details></div>'
            f'<script type="application/json" id="load-data">{data}</script></section>')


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
    band_clip = "media/board/band-basys3-amp"
    audio = (f'<div class="media band-clip"><video controls playsinline preload="none" width="1280" height="720" poster="{band_clip}-poster.jpg" '
             f'aria-label="recording of the FPGA board playing the band through a guitar amp, the art page on a laptop behind it" src="{band_clip}.mp4"></video></div>'
             '<div class="listen-mini"><audio id="demo-band" controls preload="metadata" aria-label="Smooth Grooves" '
             'src="media/audio/smooth-grooves-band.mp3"></audio><div data-band="smooth-grooves" data-audio="demo-band" data-compact></div></div>')
    grid = ('<div class="quads three">'
            + quadrant("video", "Video", "Three engines draw 640 × 480 VGA, and the same scene runs on a Basys 3 FPGA board. "
                       f"The chip has no video hardware, so the picture comes from programs alone. {source('sw/programs/vga_sync.pasm', 'vga_sync.pasm')}",
                       video, "On the board", "media/board/basys3-vga-clip.mp4")
            + quadrant("audio-board", "Live on the FPGA", "The board plays the tune below through a speaker. Chronium configures the SGTL5000 audio codec over I²C, and this real device answered.",
                       shield, "Codec test", "verification.html#lab-devices")
            + quadrant("audio", "Audio", "Three engines play a band on the FPGA board, into a guitar amp: one plays chords, one melody and bass, one drums. Below it is the simulation: tap the roll to jump. "
                       f'<a href="{REPO}/blob/main/test/board/2026-12-16-band/README.md">Board record</a>', audio, "Full piano roll", "listen.html")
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
              "A Mac reads the keys and writes Chronium’s registers. A program on Chronium makes every audio sample.",
              source(f"{lab}/synth/readings.txt", "Logs")),
             ("USB keyboard", clip("usb-keyboard-card", 640, 360, "recording of the FPGA board typing into a Mac text editor as a USB keyboard", False),
              "One engine did USB’s wire protocol and every timed answer, typing into a Mac. Python there supplied the key codes.",
              source("test/board/2026-12-10-usb-keyboard-mac-session/README.md", "Records")),
             ("UART on the scope", clip("scope-grid-clip", 640, 360, "recording of an oscilloscope screen: a UART’s edges pile up on evenly spaced lines", False),
              "UART has no clock wire. The program puts every edge on the 8.64 µs grid, whatever the byte.",
              source("docs/verification.md#lab-session-10-december-every-result", "Method: infinite persistence, one session")),
             ("Ethernet ping", big("10 of 10", "pings answered"),
              "The Ethernet program sent pings, and lwIP on a XIAO RP2040 answered. Two 3.3 V logic wires, not 10BASE-T electrically.",
              source(f"{lab}/eth/eth-pico-bench/tshark.txt", "Capture")),
             ("I²C, clock held", big("16 + 16", "bytes matched"),
              "The I²C program talked to a XIAO RP2040 holding the clock up to 1,000 µs. Random bytes matched both ways.",
              source(f"{lab}/i2c/witness/README.md", "Record"))]
    for _, _, say, _ in cards:
        assert len(say.split()) <= 20, say
    more = ('<section class="lab-cards" id="lab"><h2>From the lab, 10 December</h2>'
            '<p class="lab-lead">The Basys 3 FPGA connected to real devices and an oscilloscope.</p><div class="lab-grid">'
            + "".join(f'<article class="lab-card"><div class="lab-vis">{vis}</div><h3>{name}</h3><p>{say} {link}</p></article>'
                      for name, vis, say, link in cards) + '</div></section>')
    grid += more
    return ('<div class="demos-head"><h1 class="phone-title">Demos</h1><p>Load a new program and send a message, then see video, audio and real devices, all from programs on three engines.</p></div>'
            + load_block() + grid + '<span id="bridge"></span><span id="maple"></span><span id="on-the-board"></span>' + next_page("tour.html", "layout tour"))


# ---------------------------------------------------------------- for judges

POST = "https://blog.janestreet.com/protocol-emulator-asic-competition/"


def summary_cards(markup):
    """Submission summary tables as cards in the Results page's style (owner, 15 Dec: "tables that you can highlight",
    like the step and round cards): small pixel label, big pixel headline, one line under it. Each known table shape
    becomes cards; any other table is left for stack_table. Cell text and links are kept as written."""
    def cells(table):
        heads = [re.sub(r"<[^>]+>", "", h).strip() for h in re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S)]
        rows = [[c.strip() for c in re.findall(r"<td\b[^>]*>(.*?)</td>", r, re.S)]
                for r in re.findall(r"<tr>\s*<td\b.*?</tr>", table, re.S)]
        return heads, rows
    def one(m):
        heads, rows = cells(m[0])
        if heads == ["Blind test", "What the agents wrote", "Passed", "Predicted"]:
            return tests_bars(rows)   # bars of passes against the prediction (SITE-RULES 3.0); sumfigs.py
        if heads == ["Claim", "Record"]:
            items = [f'<li><span class="lab">Claim</span><b class="big">{claim}</b>'
                     f'<p class="rc-foot"><span>{record}</span></p></li>' for claim, record in rows]
            return f'<ol class="rounds sum-cards sum-claims">{"".join(items)}</ol>'
        if heads == ["To find", "Open"]:
            items = [f'<li><b class="big">{find}</b><p>{links}</p></li>' for find, links in rows]
            return f'<ul class="rounds sum-cards sum-find">{"".join(items)}</ul>'
        if heads == ["Instruction", "What it does", "Ticks"]:
            items = [f'<li><b class="big">{code}</b><p>{what}</p><p class="rc-foot"><span>Ticks: {ticks}</span></p></li>' for code, what, ticks in rows]
            return f'<ul class="rounds sum-cards how-instr">{"".join(items)}</ul>'
        if heads == ["The sender", "What the tool says", "Bytes misread"]:
            items = [f'<li><span class="lab">{who}</span><b class="big {"tool-flag" if said.startswith("Flagged") else "tool-ok"}">{said}</b>'
                     f'<p class="rc-foot"><span>Bytes misread: {n[0].lower() + n[1:]}</span></p></li>' for who, said, n in rows]
            return f'<ul class="rounds sum-cards how-flags how-tool">{"".join(items)}</ul>'
        if heads == ["Check", "Result", "Detail"]:   # the write-up's "Will it work on the shuttle?" (harsh judges, 21 Dec, J2)
            items = [f'<li role="row"><span class="lab" role="rowheader">{check}</span> <b class="big" role="cell">{result}</b> <p role="cell">{detail}</p></li>'
                     for check, result, detail in rows]
            return f'<ul class="rounds nine" role="table" aria-label="Will it work on the shuttle?">{"".join(items)}</ul>'
        if heads == ["Why the tool flags it", "Examples"]:
            items = [f'<li><b class="big">{why}</b><p>{eg}</p></li>' for why, eg in rows]
            return f'<ul class="rounds sum-cards how-flags">{"".join(items)}</ul>'
        return m[0]
    return re.sub(r'(?:<div class="tw">\s*)?<table>.*?</table>(?:\s*</div>)?', one, markup, flags=re.S)


HOW_FIGURES = ["engine-model", "tick-stepper", "two-copies", "proof-break", "tool-hunt", "pin-dip", "maple-sum", "dial", "split"]


def how_figures(markup):
    """The teaching figures of the Why page and the write-up (owner, 19 Dec): <!-- two-copies --> and so on become
    docs/site/how/<name>.html. The markdown on GitHub tells the same step in words, so it needs no picture there."""
    for name in HOW_FIGURES:
        if f"<!-- {name} -->" in markup:
            markup = markup.replace(f"<!-- {name} -->", (Path(__file__).parent / "how" / f"{name}.html").read_text(), 1)
    return markup


WHY_VIDEO_POSTER = "media/why-video-poster.webp"   # a still from the voiced preview (7 sent, w received); 854 x 480


def why_video(video_id=None, flourish=False):
    """The Why page's video slot (owner, 20 Dec): our own pixel poster and play button (SITE-RULES 4.5). Nothing loads
    from YouTube until a click: report.js then swaps the poster for the youtube-nocookie player. Without JavaScript the
    poster is a plain link to the video. With no id yet (sitenums.WHY_VIDEO_ID = "") the slot plays the Mac keyboard
    clip of 10 Dec in the site's own player (owner, 27 Dec), with a caption of what it shows."""
    import sitenums
    vid = sitenums.WHY_VIDEO_ID if video_id is None else video_id
    assert vid == "" or re.fullmatch(r"[\w-]{11}", vid), "sitenums.WHY_VIDEO_ID: a YouTube id is 11 characters"
    alt = "The video's opening title: the Chronium logo."
    img = f'<img src="{WHY_VIDEO_POSTER}" width="854" height="480" alt="{alt}">'
    # The play button: a right-pointing triangle drawn in whole pixels, on a square tile.
    tri = "".join(f'<rect x="{c + 3}" y="{c + 2}" width="1" height="{11 - 2 * c}"/>' for c in range(6))
    button = (f'<span class="wv-play" aria-hidden="true"><svg viewBox="0 0 13 15" width="39" height="45" shape-rendering="crispEdges">'
              f'<g fill="#100D12">{tri}</g></svg></span>')
    if not vid:
        # Until the film is uploaded: the board clip (test/board/2026-12-10-usb-keyboard-mac-session/README.md, run 212332).
        clip = "media/board/usb-keyboard-mac"
        caption = ('<figcaption class="wv-note">On an FPGA, Chronium types into a Mac as a USB keyboard. Host software chose the keys. '
                   '<a href="writeup.html#who-did-what">Who did what →</a></figcaption>')
        frame = ('<div class="wv-frame wv-clip media"><video controls muted playsinline preload="metadata" width="960" height="540" '
                 f'poster="{clip}-poster.jpg" aria-label="clip of Chronium typing into a Mac’s text editor" src="{clip}.mp4"></video></div>')
    else:
        cap = escape(sitenums.WHY_VIDEO_CAPTION)
        caption = f'<figcaption>{cap}</figcaption>'
        frame = (f'<a class="wv-frame" href="https://www.youtube.com/watch?v={vid}" data-yt="{vid}" '
                 f'aria-label="Play the video, {cap.lower()}. The YouTube player opens here.">{img}{button}</a>')
    if flourish:   # owner, 21 Dec: the round-8 vaporwave frame (pillars either side, the pixel sun on top) around the video
        frame = (f'<div class="vf-stage wv-stage"><i class="vf-sun"></i><i class="vf-col wv-l"></i>{frame}'
                 f'<i class="vf-col wv-r"></i></div>')
        # the pixel layout render beneath, its grid floor under the pillars (owner, 21 Dec: "fill out the space")
        floor = chip_mini()   # owner, 21 Dec: the turnable 3D layout under the video, in place of the still render
        return f'<figure class="why-video wv-hero" id="video">{frame}{caption}{floor}</figure>'
    return f'<figure class="why-video" id="video">{frame}{caption}</figure>'


def judges_page(text=None, render=None):
    """docs/judges.md ("Why Chronium?"; the URL stays judges.html), whole, in document order, so the site page and
    the markdown cannot drift: the title, the opening paragraph as the lead, the other paragraphs above the first '## '
    heading, then one chapter per '## ' heading. Tables become labelled cards on phones. render:
    build_site.judges_render (links to site pages where they exist, to GitHub otherwise)."""
    if text is None:
        text = (DOCS / "judges.md").read_text()
    if render is None:
        from build_site import judges_render as render
    # The playable opening (owner, 19 Dec): the site puts the figure where the markdown tells the same lesson in words.
    text, n = re.subn(r"<!-- play -->.*?<!-- /play -->", "PLAYABLE-OPENING", text, count=1, flags=re.S)
    assert n == 1, "docs/judges.md: one <!-- play --> ... <!-- /play --> passage"
    # 27 Dec: the 68-decoder section follows step 1. Steps 2 to 6 (<!-- play2 -->) come after it, as a second section.
    text, n = re.subn(r"<!-- play2 -->.*?<!-- /play2 -->", "PLAYABLE-REST", text, count=1, flags=re.S)
    assert n == 1, "docs/judges.md: one <!-- play2 --> ... <!-- /play2 --> passage"
    # The video slot (owner, 20 Dec): the site shows the player; the markdown's plain link line under the marker is
    # for GitHub readers only (tools/selfcheck.py keeps it in step with sitenums.WHY_VIDEO_ID).
    text, n = re.subn(r"<!-- video -->(?:\n\[[^\]\n]*\]\(https://www\.youtube\.com/watch\?v=[\w-]+\))?", "WHY-VIDEO", text, count=1)
    assert n == 1, "docs/judges.md: one <!-- video --> marker"
    parts = re.split(r"^## (.+)$", text, flags=re.M)
    assert len(parts) > 1, "docs/judges.md: '## ' sections follow the opening"
    heading, lead, intro = re.fullmatch(r"# (.+?)\n+(.+?)(?:\n\n(.*))?\s*", parts[0], flags=re.S).groups()
    assert "\n\n" not in lead, "docs/judges.md: the first paragraph under the title is the lead"
    lead = re.fullmatch(r"<p>(.*)</p>", render(lead).strip(), flags=re.S)[1]
    body = render(intro) if intro else ""
    play = (Path(__file__).parent / "play.html").read_text()
    cut = play.index('<div class="play-step" id="play-1">')
    play, play_rest = play[:cut] + "</section>", ('<section class="play" id="play-rest" aria-label="Playable walkthrough, '
                                                  'continued: a timing fault and how Chronium checks for it">\n') + play[cut:]
    for name, contents in zip(parts[1::2], parts[2::2], strict=True):
        rest = "PLAYABLE-REST" in contents   # the steps that follow this chapter, outside its box
        markup = summary_cards(render(contents.replace("PLAYABLE-REST", "")))
        markup = re.sub(r"<table>.*?</table>", lambda m: stack_table(m[0]), markup, flags=re.S)
        head = ('<span class="step-no">2</span>' if rest else "") + escape(name)   # the decoders are step 2 of the walkthrough
        body += chapter(re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-"), head, markup) + (play_rest if rest else "")
    assert body.count(play_rest) == 1, "docs/judges.md: <!-- play2 --> closes a '## ' section"
    body, n = re.subn(r"<p>\s*PLAYABLE-OPENING\s*</p>", lambda m: play, body, count=1)
    assert n == 1, "docs/judges.md: the playable opening"
    body, n = re.subn(r"<p>\s*WHY-VIDEO\s*</p>", lambda m: evidence_strip() + (why_video() if __import__("sitenums").WHY_VIDEO_ID else '<span id="video"></span>'), body, count=1)   # 27 Dec: until the film, the Mac clip plays on the home page and in the write-up, not here too
    assert n == 1, "docs/judges.md: the video slot, in its own paragraph above the first '## ' heading"
    # Site colours: the timing figure in its dark drawing (as on the write-up page). Each picture paragraph becomes a
    # centred figure; an italic line right under the picture is its caption; two pictures side by side are a pair.
    body = body.replace("figures/wu-claim.svg", "figures/wu-claim-dark.svg")
    # The nine-protocol tiles as the write-up page's HTML cards (owner, 15 Dec: selectable text, not a picture); the
    # italic line under the picture follows them. The markdown keeps figures/wu-nine-real.svg.
    body, n = re.subn(r'<p>\s*<img [^>]*src="figures/wu-nine-real\.svg"[^>]*>\s*(?:<em>((?:(?!</p>).)*?)</em>)?\s*</p>',
                      lambda m: nine_cards() + (f'<p class="rounds-sum">{m[1]}</p>' if m[1] else ""), body, flags=re.S)
    assert n <= 1, "docs/judges.md: one nine-protocol figure"

    # The block diagram as the page's own markup (owner, 15 Dec: no border, "do it in site"); the markdown keeps the drawing.
    body, n = re.subn(r'<p>\s*<img [^>]*src="figures/v5-block-diagram\.svg"[^>]*>\s*(?:<em>((?:(?!</p>).)*?)</em>)?\s*</p>',
                      lambda m: block_diagram(m[1] or ""), body, count=1, flags=re.S)
    assert n <= 1, "docs/judges.md: the block diagram"
    # The blind-test pipeline as the page's own markup (owner, 16 Dec: "too much words"); the markdown keeps the drawing.
    body, n = re.subn(r'<p>\s*<img [^>]*src="figures/wu-blind-flow-r5\.svg"[^>]*>\s*(?:<em>((?:(?!</p>).)*?)</em>)?\s*</p>',
                      lambda m: blind_flow(m[1] or ""), body, count=1, flags=re.S)
    assert n <= 1, "docs/judges.md: the blind-test pipeline"
    def figure(m):
        pics, cap = re.findall(r"<img [^>]*>", m[1]), m[2]
        kind = "sum-fig sum-pair" if len(pics) > 1 else "sum-fig"
        caption = f"<figcaption>{cap}</figcaption>" if cap else ""
        return f'<figure class="{kind}">{"".join(pics)}{caption}</figure>'
    body = re.sub(r"<p>((?:\s*<img [^>]*>)+)\s*(?:<em>((?:(?!</p>).)*?)</em>)?\s*</p>", figure, body, flags=re.S)
    # The Round 5 grid is an in-page figure (owner, 15 Dec: interactive, not a picture): <!-- round5-grid --> and the
    # italic line after it, its caption.
    body, n = re.subn(r'<!-- round5-grid -->\s*<p>\s*<em>((?:(?!</p>).)*?)</em>\s*</p>', lambda m: round5_grid(m[1]), body, flags=re.S)
    assert n <= 1, "docs/judges.md: one <!-- round5-grid --> marker with its italic caption"
    body = how_figures(body)
    body = phone_picture(body)   # the block diagram's phone drawing below 820 px (site review, 15 Dec)
    return doc(escape(heading), lead, "", [], f'<article class="judges">{body}</article>',
               next_page("writeup.html", "the write-up"))


# ---------------------------------------------------------------- write-up

def writeup_page(text, render, extra=None):
    """docs/writeup.md, whole, in document order. Its own '# ' heading becomes the subtitle under the page's one H1.
    Component markers (<!-- playground --> and so on) are filled in when present and ignored otherwise."""
    # The write-up's own draw summary is kept as written. Internal comments (LOCK notes) never reach the page;
    # only the component markers survive until they are replaced below.
    # The dial figure runs the five lines, so the site drops the plain listing that the markdown keeps under its marker.
    text, n = re.subn(r"(<!-- dial -->)\s*```.*?```", r"\1", text, flags=re.S)
    assert n <= 1, "docs/writeup.md: one dial"
    text = re.sub(r"<!--(?!\s*(?:playground|maple|draws|area|engine-model|tick-stepper|two-copies|proof-break|tool-hunt|pin-dip|maple-sum|dial|split|round5-grid)\s*-->).*?-->", "", text, flags=re.S)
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
    # The authorship line opens the page in italics. It is a byline, not a figure caption, so it must not end the
    # opening (27 Dec: it had, and the SQUISH toy under "Tap out four ones" was gone from the page).
    byline = paras.pop(0) if paras and re.fullmatch(r"\*(?!\*)[^*\n]+\*", paras[0].strip()) else ""
    first_fig = next((i for i, x in enumerate(paras) if is_figure(x)), len(paras))
    statement = paras[:first_fig]
    parts[0] = "\n\n".join(paras[first_fig:])
    if parts[0].strip():
        sections.append(f'<div class="writeup-intro body">{render(parts[0])}</div>')
    for heading, md in zip(parts[1::2], parts[2::2]):
        anchor = re.sub(r"[^a-z0-9]+", "-", heading.lower()).strip("-")
        contents.append((anchor, inline(heading)))
        sections.append(chapter(anchor, inline(heading), render(md)))
        if anchor == "what-s-the-chip-s-job":   # 27 Dec: it joins the opening, above the scroll figure (cut out below)
            sections[-1] = f"<!--job-->{sections[-1]}<!--/job-->"
    markup = summary_cards("".join(sections))   # the blind tests as bars, the records and short lists as cards
    # The five checks (formerly judges.html) stack as cards on phones.
    markup = re.sub(r'(id="check-it-yourself".*?)(<table>.*?</table>)', lambda m: m.group(1) + stack_table(m.group(2)), markup, count=1, flags=re.S)
    # So does "From model to layout": four columns squeeze to two or three words a line on a phone (round 9, judge 4).
    markup = re.sub(r'(id="from-model-to-layout".*?)(<table>.*?</table>)', lambda m: m.group(1) + stack_table(m.group(2)).replace("stack checks", "stack model-table", 1), markup, count=1, flags=re.S)
    # So does the claim table, the write-up's spine: one card per claim (it is never folded, see fold below).
    markup = re.sub(r'(id="what-is-claimed-and-how-it-is-checked".*?)(<table>.*?</table>)', lambda m: m.group(1) + stack_table(m.group(2)).replace("stack checks", "stack model-table", 1), markup, count=1, flags=re.S)
    # So does the Limits table: one card per limit.
    markup = re.sub(r'(id="limits".*?)(<table>.*?</table>)', lambda m: m.group(1) + stack_table(m.group(2)).replace("stack checks", "stack limits-table", 1), markup, count=1, flags=re.S)
    # The blind-test pipeline and the Round 5 grid moved here from the summary (owner, 19 Dec: page 1 is only the playable intro).
    markup, n = re.subn(r'<p>\s*<img [^>]*src="figures/wu-blind-flow-r5\.svg"[^>]*>\s*<em>((?:(?!</p>).)*?)</em>\s*</p>',
                        lambda m: blind_flow(m[1]), markup, count=1, flags=re.S)
    assert n <= 1, "the write-up's blind-test pipeline"
    markup, n = re.subn(r'<!-- round5-grid -->\s*<p>\s*<em>((?:(?!</p>).)*?)</em>\s*</p>', lambda m: round5_grid(m[1]), markup, flags=re.S)
    assert n <= 1, "the write-up's Round 5 grid"
    # The board replays become an in-page bar figure (SITE-RULES 3.0); the markdown table stays the source (sumfigs.py).
    def replays(m):
        rows = [[c.strip() for c in re.findall(r"<td\b[^>]*>(.*?)</td>", r, re.S)] for r in re.findall(r"<tr>\s*<td\b.*?</tr>", m[0], re.S)]
        return replay_bars(rows)
    markup, n = re.subn(r'<div class="tw"><table>\s*<thead>\s*<tr>\s*<th>Board replay</th>.*?</table></div>', replays, markup, count=1, flags=re.S)
    assert n <= 1, "the write-up's board-replay table"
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
    # The block diagram is the summary's in-page figure here too (owner, 16 Dec: "replace with updated fig from summary");
    # the markdown and PDF keep figures/v5-block-diagram.svg.
    markup, n = re.subn(r'<figure class="wu-fig">\s*<img [^>]*src="figures/v5-block-diagram\.svg"[^>]*>\s*(?:<figcaption>(.*?)</figcaption>)?</figure>',
                        lambda m: block_diagram(m[1] or ""), markup, count=1, flags=re.S)
    assert n == 1, "the write-up's block diagram"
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
    markup = terminal_listings(markup)
    markup = how_figures(markup)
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
    # The claim is the page's H1, in the pixel font like the landing page's big line; the lead and the story follow it,
    # then the scroll moment.
    lead = inline(statement[0]).replace("https://jeddfadhley.github.io/protocol-emulator-asic/", "") if statement else "How the chip works and how it was checked."
    lead += ('<span class="print-only"><br>Jane Street × Tiny Tapeout protocol emulator competition · '
             'jeddfadhley.github.io/protocol-emulator-asic</span>')
    story = ""
    if len(statement) > 1:
        prose = render("\n\n".join(statement[1:])).replace("https://jeddfadhley.github.io/protocol-emulator-asic/", "")
        # GitHub readers follow the "here" link to the toy. On this page the toy sits right under the line, so the link goes.
        prose, n = re.subn(r'<a href="writeup\.html#wu-squish">(.*?)</a>', r"\1", prose, count=1)
        assert n == 1, "docs/writeup.md: the opening links the SQUISH toy (writeup.html#wu-squish)"
        cut = prose.find("</p>") + 4  # owner, 22 Dec: the toy sits under the "Tap out four ones" line, full width
        assert "Tap out" in prose[:cut], "docs/writeup.md: the toy's line is the opening's second paragraph"
        by = f'<p class="wu-byline">{inline(byline)}</p>' if byline else ""
        story = f'<div class="writeup wu-story"><div class="body">{prose[:cut]}{squish_teaser()}{by}{prose[cut:]}</div></div>'
    # The chip's job (the split figure and the Mac clip) follows the opening; the scroll figure then opens
    # "What do people use today?", the section it belongs to.
    job = re.search(r"<!--job-->(.*?)<!--/job-->", markup, flags=re.S)
    if job and story:
        markup = markup.replace(job.group(0), "", 1)
        story += f'<div class="writeup wu-job">{job.group(1)}</div>'
    markup = re.sub(r"<!--/?job-->", "", markup)
    return doc(subtitle or "Write-up", lead, hook, contents,
               f'<article class="writeup">{markup}</article>',
               next_page("verification.html", "verification"), story=story)


def squish_teaser():
    """One bit at a time, using the Why page's SQUISH encoder in play.js."""
    return f'''<figure id="wu-squish" aria-label="Send bits on a SQUISH wire" hidden>
<div class="sq-head lab">SQUISH <span>1 unit = {t("squish-unit")}</span></div>
<div class="sq-controls">
  <button type="button" value="{N['squish-longer']}">Send {t("squish-longer")}</button>
  <button type="button" value="{N['squish-shorter']}">Send {t("squish-shorter")}</button>
  <button type="button">Reset</button>
</div>
<div class="sq-trace"></div>
<span class="sr-only" role="status"></span>
<figcaption>After {t("squish-low")} or {t("squish-high")} units, the gap snaps back to {t("squish-reference")}. The snap carries no data.</figcaption>
</figure>
<noscript>After four ones, SQUISH inserts a {t("squish-reference")}-unit gap that carries no data.</noscript>'''


def art_teaser():
    """One picture from the art page at the top of the write-up, so the page shows a picture without scrolling
    (owner, 16 Dec). The art page's hero, at its small sizes; it links to the art page."""
    from art import HERO, M
    stem, alt, _tag, w, h = HERO
    return (f'<figure class="wu-art"><a href="art.html"><img src="{M}{stem}-800.webp" '
            f'srcset="{M}{stem}-800.webp 800w, {M}{stem}-1600.webp 1600w" sizes="(max-width: 899px) 100vw, 320px" '
            f'width="{w}" height="{h}" alt="{escape(alt, quote=True)}" decoding="async"></a>'
            '<figcaption>A render of the chip. More on the <a href="art.html">renders page</a>.</figcaption></figure>')


def terminal_listings(markup):
    """Code listings get a terminal frame (owner, 16 Dec): a title bar with the file name, from the nearest program
    link before the listing, and three pixel squares. The code stays plain, selectable text."""
    def frame(m):
        names = re.findall(r'href="[^"]*/([\w.-]+\.(?:pasm|py|v|sh))"', markup[:m.start()])
        name = names[-1] if names else "listing"
        if "; timing: " in m[0] or "DATA CAN MOVE" in m[0] or re.search(r"; +line +\d+ ", m[0]):
            name = "timing tool"   # the assembler's report, not the program
        return (f'<figure class="term"><figcaption class="term-bar"><span class="term-dots" aria-hidden="true">'
                f'<i></i><i></i><i></i></span><span class="pix">{escape(name)}</span></figcaption>{m[0]}</figure>')
    return re.sub(r"<pre><code\b.*?</code></pre>", frame, markup, flags=re.S)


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
