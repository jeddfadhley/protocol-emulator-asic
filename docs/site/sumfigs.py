"""In-page figures for the submission summary (judges.html) and the write-up (writeup.html) only (SITE-RULES 3.0,
owner, 15 Dec: an interactive figure over a table whenever possible). Each figure is HTML with real text: a grid or
bars you hover, tap or tab to, and a readout that says what the item is and links its record. sumfigs.js wires the
readout; without it every item still shows its result and links its record, and the readout shows one worked item.

    round5_grid()          the Round 5 grid: 68 decoders, each judge's verdict and host help (sitenums ROUND5_ROWS/DETAIL)
    tests_bars(rows)       the summary's blind tests: passed against the prediction made before each test
    replay_bars(rows)      the write-up's board replays: the same 37 transmitters, by how send() fed the engines
    block_diagram(cap)     the summary's block diagram
    blind_flow(cap)        the summary's blind-test pipeline: agent, program, three runs, sigrok

The bar figures draw the rows of the markdown tables they replace (the markdown stays the source the checks read),
and assert those rows against sitenums.N so the page and the numbers cannot drift."""
import re
from html import escape
from pathlib import Path

from components import REPO, REV
from sitenums import N, ROUND5_ROWS

ROOT = Path(__file__).resolve().parents[2]
# Each judge's words for one decoder, from the same Verdicts table sitenums.ROUND5_ROWS reads (stranger/ROUND5-RESULTS.md):
# {decoder: (judge 1 model, judge 2 sigrok-cli, judge 4 RTL, host help)}. Asserted against ROUND5_ROWS row by row.
ROUND5_DETAIL = {m[0]: tuple(x.strip() for x in m[1:5]) for m in re.findall(
    r"^\| ([a-z0-9_-]+) \| ([^|]*)\| ([^|]*)\| ([^|]*)\| ([^|]*)\| [^|]*\| \*\*[a-z ]+\*\* \|$",
    (ROOT / "stranger/ROUND5-RESULTS.md").read_text(), flags=re.M)}
assert ROUND5_DETAIL.keys() == ROUND5_ROWS.keys()
assert all(d[0].startswith("PASS") == ROUND5_ROWS[k][0] and d[2].startswith("PASS") == ROUND5_ROWS[k][1]
           and (d[3] == "host help") == (ROUND5_ROWS[k][2] == "pass with host help") for k, d in ROUND5_DETAIL.items())
STATUS = {"pass": ("s-pass", "Pass", "passed every judge, no host help"),
          "fail": ("s-fail", "FAIL", "failed a judge"),
          "pass with host help": ("s-help", "Host help", "passed every judge with host help, so not counted")}
MARK = {"s-pass": "green tick", "s-fail": "pink cross", "s-help": "orange plus"}


def _of(text):
    """'65 of 68' -> (65, 68)."""
    a, b = re.fullmatch(r"(\d+) of (\d+)", text.strip()).groups()
    return int(a), int(b)


def _plain(html):
    return re.sub(r"<[^>]+>", "", html).strip()


def _item(cls, detail, inner, href=None, label=""):
    """One focusable item. detail: the readout's HTML (escaped into data-d). With an href the item is the link to its
    record (a tap first shows the detail; sumfigs.js); without one it is a focusable list item."""
    d = escape(detail, quote=True)
    if href:
        return f'<a class="fx-i {cls}" href="{escape(href, quote=True)}" data-d="{d}" aria-label="{escape(label, quote=True)}">{inner}</a>'
    return f'<div class="fx-i {cls}" tabindex="0" role="group" data-d="{d}" aria-label="{escape(label, quote=True)}">{inner}</div>'


def _r5_detail(name):
    model, sigrok, rtl, helped = ROUND5_DETAIL[name]
    cls, word, say = STATUS[ROUND5_ROWS[name][2]]
    row = lambda k, v: f'<span class="fx-k">{k}</span><span>{escape(v)}</span>'
    return (f'<p class="fx-h"><b class="lab">{escape(name)}</b> <span class="fx-st {cls}">{word}</span> {say}</p>'
            f'<p class="fx-kv">{row("Model", model)}{row("sigrok", sigrok)}{row("RTL", rtl)}'
            f'{row("Host help", "yes" if helped == "host help" else "none")}</p>'
            f'<p class="fx-go"><a href="{REPO}/tree/{REV}/stranger/{escape(name)}-r5">The agent’s program and notes →</a></p>')


def round5_grid(caption=""):
    """The Round 5 grid. 68 tiles in alphabetical order (the results file's order); each links its hand-in folder."""
    rows = ROUND5_ROWS
    assert len(rows) == 68 and all((ROOT / f"stranger/{n}-r5").is_dir() for n in rows)
    counts = {g: sum(r[2] == g for r in rows.values()) for g in STATUS}
    assert f'{counts["pass"]} of 68' == N["round5"]
    tiles = []
    for name, (_, _, grade) in rows.items():
        cls, word, say = STATUS[grade]
        inner = f'<span class="fx-n">{escape(name).replace("_", "_<wbr>")}</span><i class="fx-mk" aria-hidden="true"></i>'
        tiles.append(f'<li>{_item("r5t " + cls, _r5_detail(name), inner, f"{REPO}/tree/{REV}/stranger/{name}-r5", f"{name}: {word} ({MARK[cls]}), {say}")}</li>')
    first = "spi"   # the readout's worked item without the script: one of the two FAILs
    head = (f'<div class="fx-head"><div class="fx-stat"><p class="lab">Predicted before the test</p><p class="big fx-base">{N["round5-predicted"]} of 68</p></div>'
            f'<div class="fx-stat"><p class="lab">Passed every judge</p><p class="big">{N["round5"]}</p></div></div>')
    legend = (f'<ul class="fx-legend"><li><i class="fx-key s-pass"><i class="fx-mk"></i></i>Pass <b class="lab">{counts["pass"]}</b></li>'
              f'<li><i class="fx-key s-fail"><i class="fx-mk"></i></i>FAIL on the RTL <b class="lab">{counts["fail"]}</b></li>'
              f'<li><i class="fx-key s-help"><i class="fx-mk"></i></i>Host help, not counted <b class="lab">{counts["pass with host help"]}</b></li></ul>')
    out = (f'<div class="fx-out" aria-live="polite">{_r5_detail(first)}</div>'
           '<p class="fx-hint" hidden>Point to, tap or tab to a decoder for each judge’s verdict. Tap again to open its program.</p>')
    why = '<p class="fx-why"><b>Why it matters:</b> a new protocol costs a new program, not a new chip.</p>'
    cap = f"<figcaption>{caption}</figcaption>" if caption else ""
    return (f'<figure class="fx fx-r5" data-fx>{head}<a class="sr-only fx-skip" href="#r5-after">Skip the 68 decoders</a><ol class="fx-grid" aria-label="Round 5: sigrok’s 68 logic decoders and their grades">'
            f'{"".join(tiles)}</ol>{legend}{out}{why}{cap}</figure><span id="r5-after"></span>')


def _bar(n, total, cls="pass", tick=None, tick_label=""):
    """One pixel bar: n of total filled; tick: a dashed marker at the prediction."""
    t = (f'<i class="fx-tick{" r" if tick is not None and tick / total > 0.8 else ""}" style="left:{100 * tick / total:.2f}%"><span>{escape(tick_label)}</span></i>' if tick is not None else "")
    return f'<span class="fx-track"><i class="fx-fill {cls}" style="width:{100 * n / total:.2f}%"></i>{t}</span>'


def tests_bars(rows):
    """The summary's blind tests (rows: [test, what the agents wrote, passed, predicted], cells as rendered HTML).
    Each row: the test's label, its result, one bar of passes with the prediction marked, and what the agents wrote."""
    known = {"Round 5": (N["round5"], N["round5-predicted"]),
             "Receive test": (f'{N["receive-pass"]} of {N["receive-drawn"]}', N["receive-predicted"]),
             "GPT, a different AI family": (N["xvendor-b"], N["xvendor-b-predicted"]),
             "Invented protocols": (f'Claude {N["invented-claude"]}, GPT {N["invented-gpt"]}',
                                    f'{N["invented-claude-predicted"]} and {N["invented-gpt-predicted"]}')}
    items = []
    for test, wrote, passed, pred in rows:
        name = _plain(test)
        assert known.get(name) == (_plain(passed), _plain(pred)), (name, passed, pred, known.get(name))
        href = re.search(r'href="([^"]+)"', test)
        results = re.findall(r"(?:(Claude|GPT) )?(\d+ of \d+)", _plain(passed))
        preds = _plain(pred).split(" and ")
        assert len(results) == len(preds)
        bars, says = "", []
        for (who, res), p in zip(results, preds):
            n, total = _of(res)
            bars += (f'<span class="fx-row">{f"<span class=fx-who>{who}</span>" if who else ""}'
                     f'{_bar(n, total, tick=int(p), tick_label=f"predicted {p}")}</span>')
            assert n > int(p), (name, res, p)   # the readout's line: every result beat its prediction
            says.append(f'{who + " passed" if who else "Passed"} {res} ({round(100 * n / total)}%); I predicted {p} of {total} before the test.')
        go = f'<p class="fx-go"><a href="{href[1]}">Results →</a></p>' if href else ""
        detail = f'<p class="fx-h"><b class="lab">{escape(name)}</b> {_plain(wrote)}.</p><p>{" ".join(says)}</p>{go}'
        inner = (f'<span class="lab fx-l">{escape(name)}</span><b class="big">{_plain(passed).replace(", ", ",<br>")}</b>'
                 f'<span class="fx-bars">{bars}</span><span class="fx-w">{wrote}.{f""" <a href="{href[1]}">Results →</a>""" if href else ""}</span>')
        items.append(f'<li>{_item("fx-b", detail, inner, label=f"{name}: {_plain(passed)}, predicted {_plain(pred)}")}</li>')
    legend = ('<ul class="fx-legend"><li><i class="fx-sq"></i>Passed</li>'
              '<li><i class="fx-sq tick"></i>My prediction, published before the test</li></ul>')
    return (f'<figure class="fx fx-tests" data-fx><ol class="fx-list">{"".join(items)}</ol>{legend}'
            '<p class="fx-hint" hidden>Point to, tap or tab to a test for its numbers and record.</p><div class="fx-out" aria-live="polite" hidden></div>'
            '<p class="fx-why"><b>Why it matters:</b> every result beat the prediction published before its test.</p>'
            '<figcaption>Four blind tests. Each bar is the share that passed; the dashed mark is my prediction.</figcaption></figure>')


REPLAY_NOTE = {
    "Round 6": "Stand-in judge only: the second judge did not run, so no attempt is a PASS under the pre-registered rule.",
    "Round 7c": "First complete run, the result of record, with both judges.",
    "Round 7d": f"A partial rerun after the input grounds were added: {N['round7d-ran']} of the 37 ran; i2c and wiegand passed in 7c and were not rerun.",
    "Round 8": f"Recorded as Round 6B. I predicted {N['round8-predicted']} before it ran. sigrok’s own command-line tool, the second judge, agreed on every result.",
}


def replay_bars(rows):
    """The write-up's board replays (rows: [board replay, how send() fed the engines, decoded], rendered HTML). One bar
    per round out of the same 37, labelled with how send() fed the engines; the prediction is marked where one was made."""
    known = {"Round 6": N["round6"], "Round 7c": N["round7c"], "Round 7d": N["round7d"], "Round 8": N["round8"]}
    items = []
    for replay, fed, decoded in rows:
        name = _plain(re.search(r"<a [^>]*>(.*?)</a>", replay)[1]) if "<a " in replay else _plain(replay)
        result = re.match(r"\d+ of \d+", _plain(decoded))[0]
        assert known[name] == result, (name, decoded)
        n, total = _of(result)
        href = re.search(r'href="([^"]+)"', replay)
        dma = "DMA" in fed
        tick = int(N["round8-predicted"]) if name == "Round 8" else None
        bar = _bar(n, total, "pass" if dma else "host", tick, f"predicted {tick}" if tick else "")
        go = f'<p class="fx-go"><a href="{href[1]}">Record →</a></p>' if href else ""
        detail = (f'<p class="fx-h"><b class="lab">{escape(name)}</b> {escape(result)} decoded{escape(_plain(decoded)[len(result):])}. How <code>send()</code> fed the engines: '
                  f'{escape(_plain(fed)[:1].lower() + _plain(fed)[1:])}.</p><p>{escape(REPLAY_NOTE[name])}</p>{go}')
        inner = (f'<span class="lab fx-l">{escape(_plain(replay))}</span><b class="big">{result}</b>'
                 f'<span class="fx-bars"><span class="fx-row">{bar}</span></span><span class="fx-w">{fed}'
                 f'{"" if _plain(decoded) == result else ", " + escape(_plain(decoded)[len(result):].lstrip(", "))}.'
                 f'{f""" <a href="{href[1]}">Record →</a>""" if href else ""}</span>')
        items.append(f'<li>{_item("fx-b" + (" dma" if dma else ""), detail, inner, label=f"{name}: {_plain(decoded)}, {_plain(fed)}")}</li>')
    legend = ('<ul class="fx-legend"><li><i class="fx-sq host"></i>Fed word by word from the host</li>'
              '<li><i class="fx-sq"></i>Fed from packet RAM by DMA</li><li><i class="fx-sq tick"></i>Prediction</li></ul>')
    return (f'<figure class="fx fx-replay" data-fx><ol class="fx-list">{"".join(items)}</ol>{legend}'
            '<p class="fx-hint" hidden>Point to, tap or tab to a round for its details and record.</p><div class="fx-out" aria-live="polite" hidden></div>'
            '<p class="fx-why"><b>Why it matters:</b> the same 37 transmitters each time; only how <code>send()</code> fed the engines changed.</p>'
            '<figcaption>Board replays of 37 blind transmitters. Each bar is a separate result; none is added to another.</figcaption></figure>')


# The block diagram, for the summary only (owner, 15 Dec: "do it in site", no border; 16 Dec: "a bit too crowded").
# The content of docs/figures/v5-block-diagram.svg; each block's line is from docs/isa.md (Overview, 2.3, 2.6, 3a and 8).
# One engine slice is drawn, with a "×3" badge and two cards behind it: the three slices are identical. Each block shows
# its name only; the size and what it does are in the readout.
BLOCKS = {
    "host": ("Host", "PC or RP2040", "Loads programs and moves data over SPI."),
    "port": ("SPI host port", "", "The host’s way in: programs, data and registers, over an SPI slave interface."),
    "sram": ("Program SRAM", "512 × 16", "This engine’s own program: 512 words of 16 bits, in 8 pages of 64."),
    "engine": ("Engine", "", "Runs its program and drives or samples the pins with cycle-exact timing."),
    "crc": ("CRC", "Up to 32-bit", "Updates a checksum as each bit goes out or comes in."),
    "line": ("Line decoder", "", "Turns a received line (NRZ, NRZI, Manchester or biphase-mark) into bits, with destuffing."),
    "pins": ("Pins", "", "Up to 16, driven or sampled by the engines with exact timing."),
    "ram": ("Packet RAM + DMA", "1,024 × 16, shared by all 3", "One DMA channel per engine feeds whole frames at wire speed, without waiting on the host."),
    "mac": ("Multiply-add", "16 × 16 multiply-accumulate", "One shared unit beside the engines, used by one engine at a time."),
}


def block_diagram(caption=""):
    def block(key):
        name, sub, say = BLOCKS[key]
        d = (f'<p class="fx-h"><b class="lab">{escape(name)}</b>{f""" <span class="fx-sub">{escape(sub)}</span>""" if sub else ""}</p>'
             f'<p>{escape(say)}</p>')
        return (f'<div class="fx-i bd-b bd-{key}" tabindex="0" role="group" data-d="{escape(d, quote=True)}" '
                f'aria-label="{escape(name)}{": " + escape(sub) if sub else ""}. {escape(say)}"><span class="lab">{escape(name)}</span></div>')
    stack = ('<div class="bd-stack"><p class="lab bd-sl">Engine slice <b class="bd-x3" aria-label="times three">×3</b></p>'
             f'<div class="bd-four">{"".join(block(k) for k in ("sram", "engine", "crc", "line"))}</div></div>')
    body = (f'<div class="bd">{block("host")}<p class="bd-wire lab" aria-hidden="true">SPI</p>'
            f'<div class="bd-chip"><p class="lab bd-title">Chronium</p>{block("port")}{stack}'
            f'<div class="bd-shared">{block("ram")}{block("mac")}</div>{block("pins")}</div></div>')
    why = '<p class="fx-why"><b>Why it matters:</b> a new protocol is a new program loaded over SPI, not a new circuit.</p>'
    cap = f"<figcaption>{caption}</figcaption>" if caption else ""
    return (f'<figure class="fx fx-bd" data-fx role="group" aria-label="Block diagram: a host talks SPI to the chip; one engine slice, '
            'repeated three times, holds a program SRAM, an engine, a CRC unit and a line decoder; the slices share the pins, '
            'a packet RAM with DMA and a multiply-accumulate unit">'
            f'{body}<p class="fx-hint" hidden>Point to, tap or tab to a block for what it does.</p>'
            f'<div class="fx-out" aria-live="polite" hidden></div>{why}{cap}</figure>')


# The blind-test pipeline, for the summary only (owner, 16 Dec: "too much words"; in place of figures/wu-blind-flow-r5.svg,
# which the markdown keeps). Four stages left to right: the agent, its program, three runs, sigrok's decoder. Each run
# shows only its result; the rounds and notes are in the readout. Every blind session in these rounds was Claude Opus 5.5
# (stranger/ROUND5-PREREG.md "Every session", stranger/README.md, ROUND3.md, SWEEP.md), so one agent is drawn.
def _px(rows, cls):
    """A pixel icon from rows of '#' and '.', drawn in currentColor."""
    rects = "".join(f'<rect x="{x}" y="{y}" width="1" height="1"/>' for y, r in enumerate(rows) for x, c in enumerate(r) if c == "#")
    return (f'<svg class="fl-ic {cls}" viewBox="0 0 {len(rows[0])} {len(rows)}" shape-rendering="crispEdges" fill="currentColor" '
            f'aria-hidden="true">{rects}</svg>')


AGENT = ["....##....", "....##....", ".########.", ".#......#.", ".#.##.##.#", ".#......#.", ".#.####..#", ".########.", "..#....#..", ".########."]
PROGRAM = ["#######...", "#.....##..", "#.##...##.", "#.......#.", "#.#####.#.", "#.......#.", "#.###...#.", "#.......#.", "#.####..#.", "#########."]
DECODED = ["..........", ".........#", "........##", ".......##.", "#.....##..", "##...##...", ".##.##....", "..###.....", "...#......", ".........."]


def blind_flow(caption=""):
    def stage(cls, icon, label, d, aria):
        return (f'<li class="fl-st {cls}"><div class="fx-i fl-b" tabindex="0" role="group" data-d="{escape(d, quote=True)}" '
                f'aria-label="{escape(aria, quote=True)}">{icon}<span class="lab">{label}</span></div></li>')
    def run(label, result, rnd, d, aria):
        return (f'<div class="fx-i fl-b fl-run" tabindex="0" role="group" data-d="{escape(d, quote=True)}" aria-label="{escape(aria, quote=True)}">'
                f'<span class="lab">{label}</span><b class="big">{result}</b><small class="fl-rd">{rnd}</small></div>')
    h = lambda name, rest: f'<p class="fx-h"><b class="lab">{name}</b></p><p>{rest}</p>'
    agent = stage("fl-agent", _px(AGENT, "ic-agent"), "Claude Opus",
                  h("Fresh agent", "Each Round 5 program came from a new Claude Opus 5.5 session. It had the manual, the "
                    "programming tools and a one-page task sheet. It had no decoder source, no judge and no example programs."),
                  "Fresh agent: a new Claude Opus 5.5 session with the manual and programming tools")
    prog = stage("fl-prog", _px(PROGRAM, "ic-prog"), "Transmitter",
                 h("Transmitter", "One program per decoder, 68 in all, handed in once. "
                   "The test messages were drawn at random after the hand-in."),
                 "Transmitter program, one per decoder, handed in once")
    runs = ('<li class="fl-st fl-runs"><div class="fl-three">'
            + run("Model", N["round5-model"], "Round 5",
                  h("Model, Round 5", f"The chip’s Python model ran every program. sigrok decoded {N['round5-model']}."),
                  f"Model, Round 5: {N['round5-model']}")
            + run("RTL", N["round5-rtl"], "Round 5",
                  h("RTL, Round 5", f"The chip design, simulated: {N['round5-rtl']} passed. Three of them passed on a labelled "
                    f"rerun after a harness fault. Across every judge, {N['round5']} passed with no host help."),
                  f"RTL, Round 5: {N['round5-rtl']}")
            + run("Board", N["round8"], "Round 8",
                  h("FPGA board, Round 8", f"A different set: 37 transmitters from earlier rounds, whose agents could read the "
                    f"decoder source. Packet RAM and DMA fed the engines, and {N['round8']} decoded. Fed word by word over USB, "
                    f"the same 37 gave {N['round6'].split()[0]} in Round 6, {N['round7c'].split()[0]} in Round 7c and "
                    f"{N['round7d'].split()[0]} in Round 7d."),
                  f"FPGA board, Round 8, earlier rounds' transmitters: {N['round8']}")
            + '</div></li>')
    dec = stage("fl-dec", _px(DECODED, "ic-dec"), "sigrok decodes",
                h("sigrok decodes", "sigrok’s decoder must recover the message from the signal. A run passes only if it does."),
                "sigrok's decoder must recover the message")
    arrow = '<li class="fl-arr" aria-hidden="true"></li>'
    cap = f"<figcaption>{caption}</figcaption>" if caption else ""
    return (f'<figure class="fx fx-flow" data-fx role="group" aria-label="One blind test, left to right: a fresh Claude Opus agent '
            f'writes a transmitter; it runs on the model, {N["round5-model"]} in Round 5, on the RTL, {N["round5-rtl"]} in Round 5, '
            f'and earlier rounds’ transmitters on an FPGA board, {N["round8"]} in Round 8; sigrok’s decoder must recover the message">'
            f'<ol class="fl">{agent}{arrow}{prog}{arrow}{runs}{arrow}{dec}</ol>'
            '<p class="fx-hint" hidden>Point to, tap or tab to a step for what it shows.</p>'
            f'<div class="fx-out" aria-live="polite" hidden></div>{cap}</figure>')
