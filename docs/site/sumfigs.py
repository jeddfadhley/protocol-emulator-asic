"""In-page figures for the submission summary (judges.html) and the write-up (writeup.html) only (SITE-RULES 3.0,
owner, 15 Dec: an interactive figure over a table whenever possible). Each figure is HTML with real text: a grid or
bars you hover, tap or tab to, and a readout that says what the item is and links its record. sumfigs.js wires the
readout; without it every item still shows its result and links its record, and the readout shows one worked item.

    round5_grid()          the Round 5 grid: 68 decoders, each judge's verdict and host help (sitenums ROUND5_ROWS/DETAIL)
    tests_bars(rows)       the summary's blind tests: passed against the prediction made before each test
    replay_bars(rows)      the write-up's board replays: the same 37 transmitters, by how send() fed the engines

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
    return f'<div class="fx-i {cls}" tabindex="0" data-d="{d}" aria-label="{escape(label, quote=True)}">{inner}</div>'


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
    return (f'<figure class="fx fx-r5" data-fx>{head}<ol class="fx-grid" aria-label="Round 5: sigrok’s 68 logic decoders and their grades">'
            f'{"".join(tiles)}</ol>{legend}{out}{why}{cap}</figure>')


def _bar(n, total, cls="pass", tick=None, tick_label=""):
    """One pixel bar: n of total filled; tick: a dashed marker at the prediction."""
    t = (f'<i class="fx-tick" style="left:{100 * tick / total:.2f}%"><span>{escape(tick_label)}</span></i>' if tick is not None else "")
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
    "Round 6": "Stand-in judge only: the second decoder did not run, so no attempt is a PASS under the pre-registered rule.",
    "Round 7c": "First complete run, the result of record, with both decoders.",
    "Round 7d": f"A partial rerun after the input grounds were added: {N['round7d-ran']} of the 37 ran; i2c and wiegand passed in 7c and were not rerun.",
    "Round 8": f"Recorded as Round 6B. I predicted {N['round8-predicted']} before it ran. A second, independent decoder agreed on every result.",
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
                  f'{escape(_plain(fed))}.</p><p>{escape(REPLAY_NOTE[name])}</p>{go}')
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


# The block diagram, for the summary only (owner, 15 Dec: "do it in site", no border). The content of
# docs/figures/v5-block-diagram.svg; each block's line is from docs/isa.md (Overview, 2.3, 2.6, 3a and 8).
BLOCKS = {
    "host": ("Host", "PC or RP2040", "Loads programs and moves data over SPI."),
    "port": ("SPI host port", "", "The host’s way in: programs, data and registers, over an SPI slave interface."),
    "sram": ("Program SRAM", "512 × 16", "This engine’s own program: 512 words of 16 bits, in 8 pages of 64."),
    "engine": ("Engine", "runs the program", "Runs its program and drives or samples the pins with cycle-exact timing."),
    "crc": ("CRC", "up to 32-bit", "Updates a checksum of up to 32 bits as each bit goes out or comes in."),
    "line": ("Line decoder", "reads the wire", "Turns a received line (NRZ, NRZI, Manchester or biphase-mark) into bits, with destuffing."),
    "pins": ("Pins", "", "Up to 16 pins that the engines drive or sample with exact timing."),
    "ram": ("Packet RAM", "1,024 × 16 + DMA, shared by all 3", "One DMA channel per engine feeds whole frames at wire speed, without waiting on the host."),
    "mac": ("Multiply-add (MAC)", "16 × 16 multiply-accumulate", "One shared unit beside the engines, used by one engine at a time."),
}


def block_diagram(caption=""):
    def block(key, extra="", tab=True):
        name, sub, say = BLOCKS[key]
        d = f'<p class="fx-h"><b class="lab">{escape(name)}</b> {escape(say)}</p>'
        s = f'<small>{escape(sub)}</small>' if sub else ""
        return (f'<div class="fx-i bd-b bd-{key}{extra}" tabindex="{0 if tab else -1}" data-d="{escape(d, quote=True)}" '
                f'aria-label="{escape(name)}: {escape(say)}"><span class="lab">{escape(name)}</span>{s}</div>')
    slices = "".join(f'<div class="bd-slice"><p class="lab bd-sl">Engine slice {i}</p>'
                     + "".join(block(k, tab=i == 1) for k in ("sram", "engine", "crc", "line")) + '</div>' for i in (1, 2, 3))
    body = (f'<div class="bd">{block("host")}<p class="bd-wire lab" aria-hidden="true">SPI</p>'
            f'<div class="bd-chip"><p class="lab bd-title">Chronium · IHP 130 nm</p>{block("port")}'
            f'<div class="bd-slices">{slices}</div><div class="bd-shared">{block("ram")}{block("mac")}</div>{block("pins")}</div></div>')
    cap = f"<figcaption>{caption}</figcaption>" if caption else ""
    return (f'<figure class="fx fx-bd" data-fx role="group" aria-label="Block diagram: a host talks SPI to the chip; three engine slices, each with a program SRAM, '
            'an engine, a CRC unit and a line decoder, share the pins, a packet RAM with DMA and a multiply-accumulate unit">'
            f'{body}<p class="fx-hint" hidden>Point to, tap or tab to a block for what it does.</p>'
            f'<div class="fx-out" aria-live="polite" hidden></div>{cap}</figure>')
