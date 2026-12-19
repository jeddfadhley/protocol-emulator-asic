"""The Results page's one figure: sigrok's 68 logic-level decoders as squares, and a scope that draws the pins that passed.

Names and rounds come from the write-up figure's data (docs/figures/wu-coverage-68.svg). Each trace is the decoder's
own channels in the judged run of that attempt on the reference model, with the first texts sigrok's decoder printed
(results-traces.json, recorded by results_trace.py). A typical microcontroller's fixed peripherals stand beside the
squares as the baseline. The scroll section lights the squares round by round while one large scope draws the decoder
that has just passed; the same figure, fully lit, is its fallback (no JavaScript, reduced motion, print, short windows).
"""
import re
from html import escape
from pathlib import Path

from components import read_json
from scrolly import K, section
from sitenums import MEASUREMENT

HERE = Path(__file__).parent
BIG = (180, 48, 32)                      # the scope: columns, rows, edges of the busiest pin; drawn four pixels to the unit
LANES = {1: (24, 0), 2: (16, 8), 3: (12, 6)}   # pins shown -> (lane height, gap): the pins fill the screen
# (label, the sigrok decoder whose square it selects). Each chip is a link: with the script it puts that decoder's pins on
# the scope; without it, it goes to the write-up's protocol table (owner's site review, round 2).
BUILT_IN = [("UART", "uart"), ("SPI", "spi"), ("I²C", "i2c"), ("CAN", "can"), ("USB", "usb_signalling")]
# Trace colours (vaporwave palette on the dark card; all AA against it).
GRADIENT = ["#9B6BFF", "#E23CF2", "#FF66B8", "#FF8A7A", "#FFAA55"]   # a sunset (owner, 19 Dec)
FAMILY = ["#FF7AC8", "#5FE3F0", "#FFAA55", "#B58CFF", "#FFD86B", "#7FB2FF"]
STEPS = [(("draw 1", "draw 2"), "Judged by someone else’s decoder",
          "A fresh AI agent wrote each transmitter. sigrok’s decoder, not the project’s own receiver, judged its pins: {n} of 20 drawn at random passed."),
         (("sweep",), "The rest of the catalogue", "{n} more passed with no rule broken. Each trace is that program’s pins in the judged run."),
         (("round 3",), "Round 3", "The 18 protocols the chip already ships, and Z80, rewritten with the chip’s own programs withheld: {n} of {n}."),
         (("round 4", "follow-up"), "Round 4", "{c} more counted at a second attempt, and one dashed square: a labelled follow-up. "
                                   "<b>Why it matters:</b> a new protocol costs a new program, not a new chip.")]
FIRST = ("Usually the protocols are built in",
         '<span class="sc-usual"><i>Usually</i> a microcontroller has dedicated hardware for only a few protocols.</span> '
         '<span class="sc-here"><i>Here</i> every protocol is a program. Each square is one sigrok decoder.</span>')


def decoders():
    """[(decoder, round)] for all 68, in the order the rounds ran."""
    svg = (HERE.parent / "figures/wu-coverage-68.svg").read_text()
    texts = re.findall(r"<text[^>]*>([^<]*)</text>", svg)[1:137]
    cells = list(zip(texts[::2], texts[1::2]))
    assert len(cells) == 68 and sum(r not in ("raw only", "not yet", "not judged") for _, r in cells) == 68, cells
    return cells


def mix(stops, f):
    """Colour at f (0 to 1) along evenly spaced hex stops."""
    f = min(1, max(0, f)) * (len(stops) - 1)
    i = min(len(stops) - 2, int(f))
    a, b = (tuple(int(s[k:k + 2], 16) for k in (1, 3, 5)) for s in stops[i:i + 2])
    return "#" + "".join(f"{round(x + (y - x) * (f - i)):02X}" for x, y in zip(a, b))


def trace_path(rec, cols, box, shown):
    """One recorded window as a pixel path: every edge on a whole column, every pulse at least two columns wide."""
    lanes = rec["lanes"]
    lane, gap = LANES[len(lanes)]
    busiest = max(lanes, key=lambda ln: len(ln[2]))[2]
    first = min(ln[2][0] for ln in lanes if ln[2])
    end = busiest[shown - 1] if len(busiest) >= shown else max(ln[2][-1] for ln in lanes if ln[2])
    lead = max(1, (end - first) // 14)
    a, z = max(0, first - lead), end + lead
    top, d = (box - (len(lanes) * lane + (len(lanes) - 1) * gap)) // 2, ""
    for n, (_, level, times) in enumerate(lanes):
        level ^= sum(1 for x in times if x < a) & 1
        hi = top + n * (lane + gap)
        d += f"M0 {hi if level else hi + lane - 1}.5"
        last, at = -2, -0.5                                # risers on half pixels: crisp one-pixel lines
        for x in times:
            if not a <= x <= z:
                continue
            col = max(last + 2, round((x - a) * (cols - 1) / (z - a)))
            if col > cols - 2:
                break
            level ^= 1
            d += f"h{col - at:g}v{1 - lane if level else lane - 1}"
            last = at = col
        d += f"H{cols}"
    return d


def family(rec):
    return (rec["tags"] or ["Other"])[0]


def said(rnd, rec, measurement):
    """What the scope or readout shows for one square: [facts, the decoder's first texts]."""
    more = rec["texts"] - len(rec["said"])
    pins = f'{rec["channels"]} pin{"s" if rec["channels"] != 1 else ""}'
    rnd = "passed with host help, follow-up after a rig fix" if rnd == "follow-up" else rnd
    return (f'{rec["longname"]}{" (measurement decoder)" if measurement else ""} · {rnd} · {rec["clocks"]:,} clocks judged · {pins}',
            " · ".join(rec["said"]) + (f" … {more:,} more" if more > 0 else ""))


def figure(live):
    """The whole figure. live: the scroll stage (squares start unlit, with keyframes); otherwise every square is lit."""
    traces, cells = read_json(HERE / "results-traces.json"), decoders()
    passed = [n for n, r in cells if r != "not judged"]
    assert all(n in traces for n in passed), sorted(set(passed) - set(traces))
    # The count ends on the pre-registered number; the follow-up square (dashed) adds "+1 follow-up" (owner, 10 Dec).
    order, keys, done, counted, steps = {}, [(0, 0)], 0, 0, [FIRST]
    for i, (labels, head, line) in enumerate(STEPS, 1):
        mine = [k for k, (_, r) in enumerate(cells) if r in labels]
        for j, k in enumerate(mine):                     # one square at a time
            order[k] = i + 0.08 + 0.8 * j / len(mine)
        c = sum(cells[k][1] != "follow-up" for k in mine)
        keys += [(i + 0.08, counted), (i + 0.88, counted + c)]
        done += len(mine)
        counted += c
        steps.append((head, line.format(n=len(mine), c=c)))
    assert done == 68 == len(passed), done
    follow = [order[k] for k, (_, r) in enumerate(cells) if r == "follow-up"]
    tags = {}
    for n in passed:
        tags[family(traces[n])] = tags.get(family(traces[n]), 0) + 1
    ranked = sorted(tags, key=lambda g: (-tags[g], g))
    colour = {g: FAMILY[min(i, len(FAMILY) - 1)] for i, g in enumerate(ranked)}
    items = []
    for k, (name, rnd) in enumerate(cells):
        label = escape(name)
        if rnd == "not judged":
            items.append(f'<li class="none" tabindex="0" data-n="{label}" data-t="Not judged by sigrok-cli (a harness fault)" data-s="">'
                         f'<b>{label}</b></li>')
            continue
        rec = traces[name]
        facts, texts = (escape(x, quote=True) for x in said(rnd, rec, name in MEASUREMENT))
        cls = "pass" + ("" if live else " on") + (" none" if rnd == "follow-up" else "")   # dashed: not counted in Round 4
        items.append(f'<li class="{cls}" tabindex="0" style="--g:{mix(GRADIENT, k / 66)};--f:{colour[family(rec)]}" data-w="{label}" data-n="{label}" '
                     f'data-t="{facts}" data-s="{texts}"' + (K(c=[(order[k], 1)]) if live else "") + f'><b>{label}</b></li>')
    # Live review, 11 Dec: the headline opened at "0 of 68". The count is static; the squares still light round by round.
    count = str(counted)
    plus = (f'<p class="lab sg-plus"{K(o=[(follow[0] - 0.01, 0), (follow[0] + 0.02, 1)]) if live else ""}>+{len(follow)} follow-up</p>'
            if follow else "")
    dim = K(o=[(0.9, 1), (1.2, 0.5)]) if live else ""
    chips = "".join(f'<li><a href="new-protocols.html#every-program-with-its-size" data-pick="{d}" title="Show {p} on the scope">{p}</a></li>' for p, d in BUILT_IN)
    base = (f'<div class="stat sg-base"{dim}><p class="lab">A typical microcontroller</p>'
            f'<ul class="sg-built" aria-label="Built-in serial peripherals">{chips}</ul>'
            '<p class="say">A handful of protocols, each a hardware block, fixed when the chip is made.</p></div>')
    here = (f'<div class="stat sg-here"><p class="lab">Chronium, earlier open-book rounds</p><p class="big">{count} of {len(cells)}</p>{plus}'
            '<p class="say">Transmitters accepted by sigrok on the Python model after retries. The agents could read the decoder source. '
            '<a href="#how-the-draw-worked">How they were counted</a></p></div>')
    fams = "".join(f'<li><i class="sq" style="background:{colour[g]}"></i>{escape(g)} <b class="lab">{tags[g]}</b></li>'
                   for g in ranked[:len(FAMILY) - 1])
    rest = sum(tags[g] for g in ranked[len(FAMILY) - 1:])
    fams += f'<li><i class="sq" style="background:{FAMILY[-1]}"></i>Other sigrok tags <b class="lab">{rest}</b></li>' if rest else ""
    legend = (f'<ul class="legend sg-legend"><li><i class="sq sg-key"></i>Counted under the rules <b class="lab">{done - sum(r == "follow-up" for _, r in cells)}</b></li>'
              f'<li><i class="sq none"></i>Passed in a labelled follow-up <b class="lab">{sum(r == "follow-up" for _, r in cells)}</b></li>'
              '</ul>'
              f'<ul class="legend sg-fams" aria-label="Trace colour by the decoder’s first sigrok tag">{fams}</ul>')
    # Show the worked example before the first round and in the static fallback.
    first = "maple_bus"
    rec = traces.get(first)
    facts, texts = (escape(x) for x in said(dict(cells)[first], rec, False)) if rec else ("Waiting for the first transmitter.", "")
    style = f' style="--c:{mix(GRADIENT, [n for n, _ in cells].index(first) / 66)}"' if rec else ""
    scope = (f'<div class="sg-scope"{style}><p class="big sg-name">{first or "scope ready"}</p><p class="lab sg-how">Written by a fresh agent · judged by sigrok</p>'
             f'<p class="sg-t">{facts}</p>'
             f'<div class="sg-screen"><svg class="sg-big" viewBox="0 0 {BIG[0]} {BIG[1]}" width="{4 * BIG[0]}" height="{4 * BIG[1]}" aria-hidden="true">'
             f'<use href="{"#w-" + first if rec else ""}"/></svg><i class="sg-sweep"></i></div><p class="sg-s">{texts}</p></div>')
    hint = '<p class="sg-hint" hidden>Choose a decoder or point to a square to inspect the recorded pins.</p>'
    body = f'{scope}<ol class="sg-grid" aria-label="sigrok logic-level decoders and their outcome">{"".join(items)}</ol>{hint}'
    why = "" if live else '<p class="sg-why"><b>Why it matters:</b> a new protocol costs a new program, not a new chip.</p>'
    fig = (f'<figure class="sigs"><div class="sg-head">{base}{here}</div>{body}'
           + ("" if live else legend + why) + '</figure>')
    return fig, steps


def sprite():
    """Every trace once, as an SVG symbol; the scope draws one at a time with <use>."""
    traces = read_json(HERE / "results-traces.json")
    symbols = "".join(f'<symbol id="w-{escape(n)}" viewBox="0 0 {BIG[0]} {BIG[1]}"><path d="{trace_path(rec, *BIG)}"/></symbol>'
                      for n, rec in sorted(traces.items()))
    return f'<svg class="sg-sprite" width="0" height="0" aria-hidden="true" focusable="false">{symbols}</svg>'


def signatures():
    """The scroll section, and the sprite both of its copies draw from."""
    stage, steps = figure(True)
    static, _ = figure(False)
    # The first release's pacing (d404f73b), restored at the owner's request (review round 4, 10 Dec): 36 svh a step, no
    # holds, and the stage opens on its own first state. The later holds and the final-state preview are gone here.
    return sprite() + section("grid", static, stage, steps, track=36, first=22)   # phones: 1.5 x (22 + 6) = 42 svh, as first released
