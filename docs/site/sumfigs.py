"""In-page figures for the submission summary (judges.html) and the write-up (writeup.html) only (SITE-RULES 3.0,
owner, 15 Dec: an interactive figure over a table whenever possible). Each figure is HTML with real text: a grid or
bars you hover, tap or tab to, and a readout that says what the item is and links its record. sumfigs.js wires the
readout; without it every item still shows its result and links its record, and the readout shows one worked item.

    round5_grid()          the Round 5 grid: 68 decoders, each judge's verdict and host help (sitenums ROUND5_ROWS/DETAIL)
    invented_grid(cap)     the Results page's 30 invented protocols, Claude and GPT (stranger/results-invented/TABLE.md)
    tests_bars(rows)       the summary's blind tests: passed against the prediction made before each test
    replay_bars(rows)      the write-up's board replays: the same 37 transmitters, by how send() fed the engines
    block_diagram(cap)     the block diagram (summary and write-up)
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


R5_GROUPS = [
    # (what they are for, pixel icon, {decoder: plain name}); names checked against stranger/*-r5/NOTES.md (19 Dec)
    ("Remotes and radio", "remote", {"ir_nec": "NEC TV remote", "ir_irmp": "NEC remote (IRMP)", "ir_rc5": "Philips RC-5", "ir_rc6": "Philips RC-6", "ir_sirc": "Sony remote", "timing": "Raw remote pulses", "rc_encode": "Key fob", "ook": "Weather sensor", "dcf77": "Radio clock", "morse": "Morse code"}),
    ("Computers and games", "pad", {"maple_bus": "Dreamcast (Maple)", "usb_signalling": "USB", "usb_power_delivery": "USB-C power", "ps2": "PS/2 keyboard", "parallel": "Printer port", "ieee488": "IEEE-488", "lpc": "LPC", "z80": "Z80", "mcs48": "MCS-48", "mdio": "Ethernet MDIO"}),
    ("Cars and machines", "car", {"can": "CAN", "flexray": "FlexRay", "sae_j1850_vpw": "SAE J1850", "lfast": "LFAST", "stepper_motor": "Stepper motor", "xy2-100": "Laser scanner", "graycode": "Rotary encoder", "pwm": "Fan control"}),
    ("Cards, tags and charging", "card", {"sdcard_sd": "SD card", "sle44xx": "Smart card", "miller": "Contactless card", "wiegand": "Door reader", "em4100": "EM4100 tag", "em4305": "EM4305 tag", "t55xx": "T55xx tag", "qi": "Wireless charging"}),
    ("Lights and screens", "bulb", {"rgb_led_ws281x": "LED strip", "dali": "DALI lights", "dsi": "DSI lights", "st7735": "Colour screen", "seven_segment": "7-segment digits", "cec": "HDMI control"}),
    ("Sound", "note", {"i2s": "I2S", "spdif": "S/PDIF", "ac97": "AC ’97", "tdm_audio": "TDM audio", "guess_bitrate": "MIDI-rate serial"}),
    ("Chip to chip", "chip", {"uart": "UART", "i2c": "I2C", "spi": "SPI", "microwire": "Microwire", "onewire_link": "1-Wire", "sdq": "SDQ", "sda2506": "SDA2506 memory", "tlc5620": "Voltage output", "am230x": "Humidity sensor", "pjdl": "PJDL", "numbers_and_state": "Parallel bus", "caliper": "Digital caliper"}),
    ("Programming and test", "tool", {"jtag": "JTAG", "cjtag": "cJTAG", "swd": "SWD", "swim": "SWIM", "avr_pdi": "AVR PDI", "aud": "AUD trace", "counter": "Pulse counter", "jitter": "Jitter", "signature": "Signature analysis"}),
]
R5_ICONS = {   # 12 x 12 pixel art, one colour
    "remote": (["....aaaa....", "...aaaaaa...", "...aa..aa...", "...aaaaaa...", "...a.aa.a...", "...aaaaaa...", "...a.aa.a...", "...aaaaaa...", "...aaaaaa...", "...aaaaaa...", "....aaaa....", "............"], "#FF7AC8"),
    "pad": (["............", "............", "..aaa..aaa..", ".aaaaaaaaaa.", "aa.aaaaaa.aa", "a...aaaa.a.a", "aa.aaaaaa.aa", "aaaaaaaaaaaa", "aaaa....aaaa", "aaa......aaa", ".a........a.", "............"], "#FFAA55"),
    "car": (["............", "............", "...aaaaaa...", "..a..aa..a..", ".aa..aa..aa.", "aaaaaaaaaaaa", "aaaaaaaaaaaa", "aaaaaaaaaaaa", "a.aa.aa.aa.a", "..aa....aa..", "............", "............"], "#7FB6FF"),
    "card": (["............", "............", "aaaaaaaaaaaa", "aaaaaaaaaaaa", "a..aaaaaaaaa", "a..aaaaaaaaa", "aaaaaaaaaaaa", "aaaaaa.a.a.a", "aaaaaaaaaaaa", "aaaaaaaaaaaa", "............", "............"], "#C9A0FF"),
    "bulb": (["....aaaa....", "...aaaaaa...", "..aa.aaaaa..", "..a.aaaaaa..", "..aaaaaaaa..", "...aaaaaa...", "....aaaa....", "....aaaa....", "............", "....aaaa....", ".....aa.....", "............"], "#FFE45C"),
    "note": ([".....aaaaaa.", ".....aaaaaa.", ".....a....a.", ".....a....a.", ".....a....a.", ".....a....a.", "...aaa..aaa.", "..aaaa.aaaa.", "..aaaa.aaaa.", "...aa...aa..", "............", "............"], "#FF7AC8"),
    "chip": (["...a.aa.a...", "...a.aa.a...", "..aaaaaaaa..", "aaa......aaa", "..a......a..", "aaa......aaa", "aaa......aaa", "..a......a..", "aaa......aaa", "..aaaaaaaa..", "...a.aa.a...", "...a.aa.a..."], "#FFAA55"),
    "tool": ([".......aaa..", "......aa....", "......aa...a", "......aaa.aa", "......aaaaaa", ".....aaaaaa.", "....aaa.....", "...aaa......", "..aaa.......", ".aaa........", ".aa.........", "............"], "#7FB6FF"),
}
assert sorted(n for _, _, g in R5_GROUPS for n in g) == sorted(ROUND5_ROWS)
_LOW = "One of its wires started low instead of high. The model’s test setup had hidden that."
R5_WHY = {"spi": _LOW, "wiegand": _LOW, "avr_pdi": "It sent the right signal, but the host computer had to help, so I don’t count it."}
assert set(R5_WHY) == {k for k, r in ROUND5_ROWS.items() if r[2] != "pass"}


def _icon(name):
    rows, col = R5_ICONS[name]
    assert all(len(r) == 12 for r in rows) and len(rows) == 12, name
    px = "".join(f'<rect x="{x}" y="{y}" width="1" height="1"/>' for y, r in enumerate(rows) for x, c in enumerate(r) if c == "a")
    return f'<svg class="r5-ic" viewBox="0 0 12 12" width="24" height="24" shape-rendering="crispEdges" fill="{col}" aria-hidden="true">{px}</svg>'


def _r5_detail(name, plain):
    cls, word, _ = STATUS[ROUND5_ROWS[name][2]]
    say = R5_WHY.get(name, "The simulated chip sent it, and sigrok read it back.")
    alias = "" if plain.lower() == name else f' <span class="r5-id">sigrok calls it {escape(name)}</span>'
    return (f'<p class="fx-h"><b>{escape(plain)}</b> <span class="fx-st {cls}">{word}</span>{alias}</p>'
            f'<p>{say} <a href="{REPO}/tree/{REV}/stranger/{escape(name)}-r5">See the program →</a></p>')


def round5_grid(caption=""):
    """The Round 5 tiles, grouped by what each protocol is for, under plain names (owner, 19 Dec: prettier, less text).
    Each tile links its hand-in folder; the judges' raw verdicts stay in stranger/ROUND5-RESULTS.md."""
    rows = ROUND5_ROWS
    assert len(rows) == 68 and all((ROOT / f"stranger/{n}-r5").is_dir() for n in rows)
    counts = {g: sum(r[2] == g for r in rows.values()) for g in STATUS}
    assert f'{counts["pass"]} of 68' == N["round5"]
    groups = []
    for title, icon, items in R5_GROUPS:
        tiles = []
        for name, plain in items.items():
            cls, word, say = STATUS[rows[name][2]]
            mk = "" if cls == "s-pass" else '<i class="fx-mk" aria-hidden="true"></i>'
            tiles.append(f'<li>{_item("r5t " + cls, _r5_detail(name, plain), escape(plain) + mk, f"{REPO}/tree/{REV}/stranger/{name}-r5", f"{plain} ({name}): {word} ({MARK[cls]}), {say}")}</li>')
        groups.append(f'<section class="r5-g"><p class="r5-t">{_icon(icon)}{title}</p><ol class="r5-c">{"".join(tiles)}</ol></section>')
    n, total = _of(N["round5"])
    pred = int(N["round5-predicted"])
    head = (f'<div class="r5-head"><p class="big">{N["round5"]} passed</p>'
            f'<div class="r5-bar">{_bar(n, total, tick=pred, tick_label=f"I predicted {pred}")}</div></div>')
    out = ('<div class="fx-out" aria-live="polite" hidden></div>'
           '<p class="fx-hint" hidden>Tap or click a tile to see how it went. Its link opens the program on GitHub.</p>')
    why = (f'<p class="fx-why"><b>Why it matters:</b> {68 - int(N["blind-shipped"])} of these targets had no program of mine, '
           'and the agents never saw my program files.</p>')
    cap = f"<figcaption>{caption}</figcaption>" if caption else ""
    return (f'<figure class="fx fx-r5" data-fx>{head}<a class="sr-only fx-skip" href="#r5-after">Skip the 68 decoders</a>'
            f'<div class="r5-groups">{"".join(groups)}</div>{out}{why}{cap}</figure><span id="r5-after"></span>')


def _bar(n, total, cls="pass", tick=None, tick_label=""):
    """One pixel bar: n of total filled; tick: a dashed marker at the prediction."""
    t = (f'<i class="fx-tick{" r" if tick is not None and tick / total > 0.8 else ""}" style="left:{100 * tick / total:.2f}%"><span>{escape(tick_label)}</span></i>' if tick is not None else "")
    return f'<span class="fx-track"><i class="fx-fill {cls}" style="width:{100 * n / total:.2f}%"></i>{t}</span>'


# The invented protocols (owner, 20 Dec): {id: (name, the idea in a few words)}, worded from each stranger/inv/<id>/SPEC.md title.
INVENTED = {
    "f02b": ("RATIOSTROBE", "where a pulse sits in its slot"), "f04b": ("TURNSTILE", "two wires turn a dial"), "f05a": ("GAPQUAD-251", "the length of each gap"),
    "f07a": ("TRITOGGLE", "one wire, the other, or both"), "f08b": ("SWL-4", "pulse width hides a fourth bit"), "f09a": ("NINEPAIR", "pairs of run lengths"),
    "f09b": ("TRIWALK", "the step between run lengths"), "f10b": ("ORDINAL-4", "the order four wires toggle"), "f11b": ("SKEW-PAIR", "which wire leads, and by how much"),
    "f12a": ("ABACUS", "channels share digit slots"), "f12b": ("PLAID", "channels woven bit by bit"), "f14b": ("SEESAW", "the gap between two wires’ pulses"),
    "f15b": ("STAIRWALK", "two wires climb a staircase"), "f16a": ("TESSERA-1", "codes of different lengths"), "f17b": ("NOTCH", "one edge’s place in a slot"),
    "f01b": ("TWO-OF-FOUR", "two long runs in every four"), "f02a": ("HEXPAIR", "a pulse in one of six slots"), "f03a": ("RUNTRIT", "every run is one of three widths"),
    "f03b": ("TESSERA", "four pulse widths"), "f04a": ("QUARUN", "four run lengths"), "f05b": ("RAILFLIP-T2", "which wire toggles is the bit"),
    "f06a": ("TALLY", "count the clock pulses"), "f07b": ("SEESAW", "count the toggles in each turn"), "f08a": ("OTQ-4", "odd-sized sets of wires toggle"),
    "f11a": ("STAIRCASE-RUNS", "a staircase sets the speed"), "f13a": ("QUINTRUN", "repairs its own errors"), "f13b": ("WEAVE-8", "woven codes that repair errors"),
    "f15a": ("TURNSTILE", "edge direction plus time"), "f17a": ("SEESAW", "the ratio of high to low"), "f18b": ("SEESAW", "pulse bursts on alternate wires")}
INVENTED_ROWS = {m[0]: (m[1], m[2], m[3]) for m in re.findall(r"^\| (f\d\d[ab]) \| [^|]* \| (rx|tx) \| ([^|]*?) \| ([^|]*?) \|$",
                                                            (ROOT / "stranger/results-invented/TABLE.md").read_text(), flags=re.M)}
assert INVENTED_ROWS.keys() == INVENTED.keys() and len(INVENTED) == 30
assert all(f"# {n}" .upper() in (ROOT / f"stranger/inv/{k}/SPEC.md").read_text().splitlines()[0].upper() for k, (n, _) in INVENTED.items())
assert {v for r in INVENTED_ROWS.values() for v in r[1:]} == {"PASS", "pass with host help"}
assert all(sum(r[i] == "PASS" for r in INVENTED_ROWS.values()) == int(N[k].split()[0]) for i, k in ((1, "invented-claude"), (2, "invented-gpt")))


def invented_grid(caption=""):
    """The 30 invented protocols (results.html): one tile each, with Claude's and GPT's result. Green tick: pass; orange plus: host help."""
    icons = {"tx": "M1 10h3v-6h4v6h3v-6h4v1h-3v6h-5v-6h-2v6h-5zM1 13h14v1h-14z", "rx": "M3 2h7v7h-7zM4 3v5h5v-5zM9 9h2v1h1v1h1v1h1v2h-2v-1h-1v-1h-1v-1h-1z"}
    groups = []
    for way, title, colour in (("tx", "Send it", "#FF66B8"), ("rx", "Read it", "#9B6BFF")):
        tiles = []
        for k, (name, idea) in INVENTED.items():
            d, *res = INVENTED_ROWS[k]
            if d != way:
                continue
            marks, says, links, label = "", [], [], []
            for who, v in zip(("Claude", "GPT"), res):
                cls = "s-pass" if v == "PASS" else "s-help"
                marks += f'<span class="iv-r {cls}">{who}<i class="fx-mk" aria-hidden="true"></i></span>'
                says.append(f'<span class="fx-st {cls}">{who}: {"Pass" if v == "PASS" else "Host help"}</span>')
                label.append(f'{who} {"passed" if v == "PASS" else "needed host help"}')
                links.append(f'<a href="{REPO}/tree/{REV}/stranger/{k}-inv-{who.lower()}">{who}’s program</a>')
                assert (ROOT / f"stranger/{k}-inv-{who.lower()}").is_dir()
            idea_s = idea[0].upper() + idea[1:]
            helped = "" if res == ["PASS", "PASS"] else " The host built a lookup table, so I don’t count that as a pass."
            detail = f'<p class="fx-h"><b>{escape(name)}</b> {"".join(says)}</p><p>{escape(idea_s)}.{helped}</p>'
            # The tile opens in place (details/summary) to its rules and both programs, so each tile's links come
            # right after it for the keyboard and without the script, and pointing at another tile never moves them.
            inner = f"<b>{escape(name)}</b><span class=iv-i>{escape(idea_s)}</span><span class=iv-m>{marks}</span>"
            aria = escape(f"{name}: {idea}. " + ", ".join(label) + ". Open for the rules and both programs.", quote=True)
            more = f'<a href="{REPO}/blob/{REV}/stranger/inv/{k}/SPEC.md">The rules</a> · {" · ".join(links)}'
            tiles.append(f'<li><details class="iv-x"><summary class="fx-i iv-t" data-d="{escape(detail, quote=True)}" aria-label="{aria}">'
                         f'{inner}</summary><p class="iv-l">{more}</p></details></li>')
        assert len(tiles) == 15
        full = [sum(INVENTED_ROWS[k][i] == "PASS" for k in INVENTED if INVENTED_ROWS[k][0] == way) for i in (1, 2)]
        groups.append(f'<section class="iv-g"><p class="r5-t"><svg class="r5-ic" viewBox="0 0 16 16" width="24" height="24" shape-rendering="crispEdges" fill="{colour}" aria-hidden="true"><path fill-rule="evenodd" d="{icons[way]}"/></svg>'
                      f'{title}<span class="iv-n">Claude {full[0]} of 15 · GPT {full[1]} of 15</span></p><ol class="iv-c">{"".join(tiles)}</ol></section>')
    bars = "".join(f'<span class="fx-row"><span class="fx-who">{who}</span>{_bar(*_of(N[f"invented-{v}"]), tick=int(N[f"invented-{v}-predicted"]), tick_label="I predicted " + N[f"invented-{v}-predicted"])}<b class="iv-b">{N[f"invented-{v}"]}</b></span>'
                   for who, v in (("Claude", "claude"), ("GPT", "gpt")))
    cap = f"<figcaption>{caption}</figcaption>" if caption else ""
    return (f'<figure class="fx fx-r5 fx-iv" data-fx><div class="iv-head">{bars}</div>{"".join(groups)}'
            '<div class="fx-out" aria-live="polite" hidden></div><p class="fx-hint" hidden>Pick a protocol to see its idea. Open it for its rules and both programs.</p>'
            f'<p class="fx-why"><b>Why it matters:</b> a reviewer checked that none copied a published protocol, and the chip’s design was already frozen.</p>{cap}</figure>')


def tests_bars(rows):
    """The summary's blind tests (rows: [test, what the agents wrote, passed, predicted], cells as rendered HTML).
    Each row: the test's label, its result, one bar of passes with the prediction marked, and what the agents wrote."""
    known = {"Transmitter test": (N["round5"], N["round5-predicted"]),
             "Receive test": (f'{N["receive-pass"]} of {N["receive-drawn"]}', N["receive-predicted"]),
             "GPT, a different AI family": (N["xvendor-b"], N["xvendor-b-predicted"]),
             "Invented protocols": (f'Claude {N["invented-claude"]}, GPT {N["invented-gpt"]}',
                                    f'Claude {N["invented-claude-predicted"]}, GPT {N["invented-gpt-predicted"]}')}
    items = []
    for test, wrote, passed, pred in rows:
        name = _plain(test)
        assert known.get(name) == (_plain(passed), _plain(pred)), (name, passed, pred, known.get(name))
        href = re.search(r'href="([^"]+)"', test)
        results = re.findall(r"(?:(Claude|GPT) )?(\d+ of \d+)", _plain(passed))
        preds = re.findall(r"\d+", _plain(pred))
        assert len(results) == len(preds)
        bars, says = "", []
        for (who, res), p in zip(results, preds):
            n, total = _of(res)
            bars += (f'<span class="fx-row">{f"<span class=fx-who>{who}</span>" if who else ""}'
                     f'{_bar(n, total, tick=int(p), tick_label=f"predicted {p}")}</span>')
            assert n > int(p), (name, res, p)   # the readout's line: these four beat their predictions
            says.append(f'{who + " passed" if who else "Passed"} {res} ({round(100 * n / total)}%); I predicted {p} of {total} before the test.')
        # GPT and Fable site reviews, 16 Dec: the record's literal reading travels with the 29 of 30 (stranger/XVENDOR-RESULTS.md,
        # "The reviewer's decisions, and the literal reading"). The headline uses the review's decisions, fixed before the seed.
        literal = f' A literal reading of the host-help rule gives {N["xvendor-b-literal"]}.' if name == "GPT, a different AI family" else ""
        go = f'<p class="fx-go"><a href="{href[1]}">Results →</a></p>' if href else ""
        detail = f'<p class="fx-h"><b class="lab">{escape(name)}</b> {_plain(wrote)}.</p><p>{" ".join(says)}{literal}</p>{go}'
        inner = (f'<span class="lab fx-l">{escape(name)}</span><b class="big">{_plain(passed).replace(", ", ",<br>")}</b>'
                 f'<span class="fx-bars">{bars}</span><span class="fx-w">{wrote}.{literal}{f""" <a href="{href[1]}">Results →</a>""" if href else ""}</span>')
        items.append(f'<li>{_item("fx-b", detail, inner, label=f"{name}: {_plain(passed)}, predicted {_plain(pred)}")}</li>')
    legend = ('<ul class="fx-legend"><li><i class="fx-sq"></i>Passed</li>'
              '<li><i class="fx-sq tick"></i>My prediction, published before the test</li></ul>')
    return (f'<figure class="fx fx-tests" data-fx><ol class="fx-list">{"".join(items)}</ol>{legend}'
            '<p class="fx-hint" hidden>Point to, tap or tab to a test for its numbers and record.</p><div class="fx-out" aria-live="polite" hidden></div>'
            '<p class="fx-why"><b>Why it matters:</b> each prediction was published before its test, so the bar could not move. These four beat theirs. '
            f'The <a href="results.html#round-6">first board replay</a> missed its own: I predicted {N["round6-predicted-pass"]} passes and {N["round6"].split()[0]} decoded. A faster link gave 21, as the board section explains.</p>'
            '<figcaption>Four blind tests. Each bar is the share that passed. The dashed mark is my prediction.</figcaption></figure>')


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
            '<p class="fx-why"><b>Why it matters:</b> the same 37 transmitters each time. Round 8 changed how <code>send()</code> fed the engines. The rounds also differ in host read time, input grounds and judges.</p>'
            '<figcaption>Board replays of 37 blind transmitters. Each bar is a separate result; none is added to another.</figcaption></figure>')


# The block diagram, for the summary and the write-up (owner, 15 Dec: "do it in site", no border; 16 Dec: "a bit too crowded", then
# "it should look like a block diagram"). An inline SVG with real text: blocks joined by wires that show how data flows,
# left to right (host, chip, pins); a second layout runs top to bottom on a phone. The blocks and their links are those of
# docs/figures/v5-block-diagram.svg and docs/isa.md (Overview, 2.3, 2.6, 3a and 8). One engine slice is drawn, with two
# cards behind it and a "×3" badge: the three slices are identical. Each block shows its name only; the size and what it
# does are in the readout, and pointing to a block lights the wires it joins.
BLOCKS = {
    "host": ("Host", "PC or RP2040", "Loads programs and moves data over SPI."),
    "port": ("SPI host port", "", "The host’s way in: programs, data and registers, over an SPI slave interface."),
    "sram": ("Program SRAM", "512 × 16", "This engine’s own program: 512 words of 16 bits, in 8 pages of 64."),
    "engine": ("Engine", "", "Runs its program and drives or samples the pins."),
    "crc": ("CRC", "Up to 32-bit", "Updates a checksum as each bit goes out or comes in."),
    "line": ("Line decoder", "", "Turns a received line (NRZ, NRZI, Manchester or biphase-mark) into bits, with destuffing."),
    "pins": ("Pins", "", "Twenty: eight work both ways, seven are outputs and five are inputs. The engines drive and sample them with exact timing."),
    "ram": ("Packet RAM + DMA", "1,024 × 16, shared by all 3", "One DMA channel per engine feeds whole frames at wire speed, without waiting on the host."),
    "mac": ("Multiply-add", "16 × 16 multiply-accumulate", "One shared unit beside the engines, used by one engine at a time."),
}
ROLE = {"host": "ctl", "port": "ctl", "sram": "eng", "engine": "eng", "crc": "eng", "line": "eng", "ram": "sh", "mac": "sh", "pins": "pin"}
# Each layout: the view box, the chip outline and its label, the engine slice (front card) and its "×3" title, each
# block's box and label lines, each wire as (blocks it joins, points, arrow at the start, arrow at the end), and the bus
# labels. Wires run at right angles; an arrow marks each end that data flows into.
BD_WIDE = dict(
    view=(812, 400), chip=(130, 8, 614, 384), chip_lab=(144, 28), slice=(282, 44, 376, 192), slice_lab=(298, 64),
    blocks={"host": (4, 160, 88, 56, ["HOST"]), "port": (150, 160, 96, 56, ["SPI HOST", "PORT"]),
            "sram": (298, 80, 104, 48, ["PROGRAM", "SRAM"]), "engine": (434, 80, 96, 136, ["ENGINE"]),
            "crc": (298, 168, 104, 48, ["CRC"]), "line": (554, 80, 88, 48, ["LINE", "DECODER"]),
            "ram": (344, 296, 144, 56, ["PACKET RAM", "+ DMA"]), "mac": (508, 296, 132, 56, ["MULTIPLY-", "ADD"]),
            "pins": (744, 40, 48, 320, ["PINS"])},
    wires=[("host port", [(92, 188), (150, 188)], 1, 1), ("port sram", [(198, 160), (198, 104), (298, 104)], 0, 1),
           ("port ram", [(198, 216), (198, 324), (344, 324)], 1, 1), ("sram engine", [(402, 104), (434, 104)], 0, 1),
           ("crc engine", [(402, 192), (434, 192)], 1, 1), ("line engine", [(554, 104), (530, 104)], 0, 1),
           ("engine pins", [(530, 196), (744, 196)], 0, 1), ("pins line", [(744, 104), (642, 104)], 0, 1),
           ("engine ram", [(452, 216), (452, 296)], 1, 1), ("engine mac", [(520, 216), (520, 296)], 1, 1)],
    bus=[(111, 180, "SPI"), (778, 380, "20 PINS")], stubs="right")
BD_TALL = dict(
    view=(360, 484), chip=(4, 64, 352, 360), chip_lab=(14, 82), slice=(20, 236, 304, 140), slice_lab=(24, 226),
    blocks={"host": (120, 4, 120, 44, ["HOST"]), "port": (120, 84, 120, 44, ["SPI HOST", "PORT"]),
            "ram": (24, 156, 144, 44, ["PACKET RAM", "+ DMA"]), "mac": (192, 156, 144, 44, ["MULTIPLY-ADD"]),
            "sram": (28, 252, 76, 48, ["PROGRAM", "SRAM"]), "engine": (124, 252, 96, 48, ["ENGINE"]),
            "crc": (240, 252, 76, 48, ["CRC"]), "line": (124, 320, 72, 40, ["LINE", "DECODER"]),
            "pins": (20, 424, 320, 24, ["PINS"])},
    wires=[("host port", [(180, 48), (180, 84)], 1, 1), ("port ram", [(144, 128), (144, 156)], 1, 1),
           ("port sram", [(120, 106), (12, 106), (12, 276), (28, 276)], 0, 1), ("sram engine", [(104, 276), (124, 276)], 0, 1),
           ("crc engine", [(220, 276), (240, 276)], 1, 1), ("engine ram", [(164, 252), (164, 200)], 1, 1),
           ("engine mac", [(200, 252), (200, 200)], 1, 1), ("line engine", [(160, 320), (160, 300)], 0, 1),
           ("engine pins", [(208, 300), (208, 424)], 0, 1), ("pins line", [(160, 424), (160, 360)], 0, 1)],
    bus=[(200, 61, "SPI"), (180, 476, "20 PINS")], stubs="below")


def _arrow(tip, frm):
    """A pixel arrowhead (three 2-px steps) at tip, pointing away from frm."""
    (x, y), (fx, fy) = tip, frm
    dx, dy = (x > fx) - (x < fx), (y > fy) - (y < fy)
    out = []
    for k in range(3):
        h, a0, a1 = 1 + 2 * k, 2 * k, 2 * k + 2
        if dx:
            xs = sorted((x - dx * a0, x - dx * a1))
            out.append(f'<rect x="{xs[0]}" y="{y - h}" width="2" height="{2 * h}"/>')
        else:
            ys = sorted((y - dy * a0, y - dy * a1))
            out.append(f'<rect x="{x - h}" y="{ys[0]}" width="{2 * h}" height="2"/>')
    return "".join(out)


def _bd_svg(L, cls, block):
    W, H = L["view"]
    cx, cy, cw, ch = L["chip"]
    sx, sy, sw, sh = L["slice"]
    g = [f'<svg class="bd-svg {cls}" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="presentation">',
         f'<rect class="bd-chip" x="{cx}" y="{cy}" width="{cw}" height="{ch}"/>',
         f'<text class="bd-t bd-mut" x="{L["chip_lab"][0]}" y="{L["chip_lab"][1]}" aria-hidden="true">CHRONIUM</text>']
    for o in (16, 8):   # the two slices behind the one drawn
        g.append(f'<rect class="bd-slice" x="{sx + o}" y="{sy + o}" width="{sw}" height="{sh}"/>')
    g.append(f'<rect class="bd-slice" x="{sx}" y="{sy}" width="{sw}" height="{sh}"/>')
    g.append(f'<text class="bd-t bd-sl" x="{L["slice_lab"][0]}" y="{L["slice_lab"][1]}" aria-hidden="true">ENGINE SLICE'
             f'<tspan class="bd-x3" dx="8">×3</tspan></text>')
    for keys, pts, a0, a1 in L["wires"]:
        path = " ".join(f"{x},{y}" for x, y in pts)
        arr = (_arrow(pts[0], pts[1]) if a0 else "") + (_arrow(pts[-1], pts[-2]) if a1 else "")
        g.append(f'<g class="bd-w" data-k="{keys}" aria-hidden="true"><polyline points="{path}"/>{arr}</g>')
    px, py, pw, ph, _ = L["blocks"]["pins"]
    if L["stubs"] == "right":
        stubs = "".join(f'<rect x="{px + pw}" y="{py + 8 + i * (ph - 16) // 19 - 1}" width="8" height="2"/>' for i in range(20))
    else:
        stubs = "".join(f'<rect x="{px + 8 + i * (pw - 16) // 19 - 1}" y="{py + ph}" width="2" height="8"/>' for i in range(20))
    g.append(f'<g class="bd-stubs" aria-hidden="true">{stubs}</g>')
    for x, y, t in L["bus"]:
        g.append(f'<text class="bd-t bd-mut bd-bus" x="{x}" y="{y}" text-anchor="middle" aria-hidden="true">{t}</text>')
    for key, (x, y, w, h, lines) in L["blocks"].items():
        g.append(block(key, x, y, w, h, lines))
    return "".join(g) + "</svg>"


def block_diagram(caption=""):
    def block(key, x, y, w, h, lines):
        name, sub, say = BLOCKS[key]
        d = (f'<p class="fx-h"><b class="lab">{escape(name)}</b>{f""" <span class="fx-sub">{escape(sub)}</span>""" if sub else ""}</p>'
             f'<p>{escape(say)}</p>')
        t0 = y + h / 2 - (len(lines) - 1) * 8 + 4.5
        text = "".join(f'<text class="bd-t" x="{x + w / 2:g}" y="{t0 + i * 16:g}" text-anchor="middle">{escape(t)}</text>'
                       for i, t in enumerate(lines))
        return (f'<g class="fx-i bd-b bd-{ROLE[key]}" data-k="{key}" tabindex="0" role="group" data-d="{escape(d, quote=True)}" '
                f'aria-label="{escape(name)}{": " + escape(sub) if sub else ""}. {escape(say)}">'
                f'<rect x="{x}" y="{y}" width="{w}" height="{h}"/>{text}</g>')
    body = _bd_svg(BD_WIDE, "bd-wide", block) + _bd_svg(BD_TALL, "bd-tall", block)
    why = '<p class="fx-why"><b>Why it matters:</b> a new protocol is a new program loaded over SPI, not a new circuit.</p>'
    cap = f"<figcaption>{caption}</figcaption>" if caption else ""
    return (f'<figure class="fx fx-bd" data-fx role="group" aria-label="Block diagram: a host talks SPI to the chip’s SPI host '
            'port, which loads each engine slice’s program SRAM and reads and writes the packet RAM. One engine slice, repeated '
            'three times, holds a program SRAM that feeds its engine, a CRC unit and a line decoder that feeds the engine from '
            'the pins. The engines share the packet RAM with DMA and a multiply-accumulate unit, and drive and sample the 20 protocol pins">'
            f'<div class="bd">{body}</div><p class="fx-hint" hidden>Point to, tap or tab to a block for what it does.</p>'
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
                    "programming tools and a one-page task sheet. It had no decoder source, no judge and none of my program files."),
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
                  h("FPGA board, Round 8", f"A different set, from earlier rounds whose agents could read the decoder source. Of those 68 "
                    f"transmitters, 37 can be recorded with a four-channel analyser and no device answering; the other 31 "
                    f"need more channels, a faster analyser or a device. Packet RAM and DMA fed the engines, and {N['round8']} decoded. Fed word by word over USB, "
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
