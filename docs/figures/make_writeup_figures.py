"""Figures for docs/writeup.md (the wu-*.svg files), in the dark palette of make_v5_figures.py.

Run from anywhere: python3 docs/figures/make_writeup_figures.py
The board charts read the XIAO RP2040 probe results in docs/figures/data/board-probe-2026-12-09/
(copies of reflex.json and bridge.json from branch board-probe, docs/board-probe-2026-12-09/).
"""
import json
import os
import sys

from make_v5_figures import C, PIX, PIX_FACE, Svg

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data", "board-probe-2026-12-09")
sys.path.insert(0, os.path.join(HERE, "..", "site"))
from sitenums import N, ROUND5_ROWS, STORY_SHORT  # noqa: E402
from board import expected, measured_band  # noqa: E402  (the binning rule the site charts use)  (numbers drawn in wu-claim.svg come from here)


def poly(s, pts, cls="ln", extra=""):
    s.o.append(f'<polyline class="{cls}" points="{" ".join(f"{x},{y}" for x, y in pts)}"{extra}/>')


def rect(s, x, y, w, h, fill, stroke="none", sw=1.5, dash=None, rx=0):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    s.o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d}/>')


# ------------------------------------------------------------ 1. how a protocol runs
def how_it_runs():
    s = Svg(250, "How a protocol runs on Chronium",
            "A host computer or microcontroller loads programs over four SPI pins. Inside the chip, three engines "
            "each run their own program from their own memory and drive the 20 protocol pins, which connect to the "
            "device or wire under test. After loading, the engines keep time on their own.")
    s.title(16, 30, "How a protocol runs")
    s.box(16, 90, 150, 90, "g", 6)
    s.label(16, 90, 150, 90, "Host", ("computer or", "microcontroller"))
    s.arrow(168, 135, 238, 135)
    s.text(203, 122, "SPI", 14, "m", "middle")
    s.text(203, 156, "4 pins", 13, "m", "middle")
    s.o.append(f'<rect class="fr" x="242" y="50" width="330" height="180" rx="8"/>')
    s.title(256, 72, "Chronium", "t")
    for i in range(3):
        y = 86 + i * 46
        s.box(262, y, 290, 38, "n", 5)
        s.text(276, y + 25, f"Engine {i}", 15, "nt", bold=True)
        s.text(372, y + 25, "runs its own program", 13, "t")
    s.arrow(574, 135, 636, 135, both=True)
    s.text(605, 122, "20 pins", 13, "m", "middle")
    s.box(640, 90, 144, 90, "b", 6)
    s.label(640, 90, 144, 90, "Device", ("or wire", "(UART, USB, ...)"))
    s.save("wu-how-it-runs.svg")


# ------------------------------------------------------------ 2. tick ruler
def tick_ruler():
    # uart_tx.pasm with CLKDIV 4: one tick = 5 clocks = 100 ns at 50 MHz. Byte 0x55, LSB first.
    s = Svg(330, "Calculating an edge time with the tick rule",
            "The shipped UART transmitter with CLKDIV 4, so one tick is 5 clocks, 100 ns at 50 MHz. pull takes "
            "tick 0, the start bit falls at tick 1, data bit n starts at tick 9 + 8n and the stop bit at tick 73. "
            "Every data bit is out (1 tick) plus jmp with delay 6 (7 ticks) = 8 ticks. So data bit 3 starts at "
            "tick 33 = 165 clocks = 3.30 microseconds after the pull.")
    s.title(16, 30, "Reading an edge time off the program")
    x0, px = 44, 9.0          # tick 0 at x0, px pixels per tick
    X = lambda t: x0 + t * px
    # instruction blocks
    blocks = [(0, 1, "", "g"), (1, 9, "set 0 [7]", "g")]
    for n in range(8):
        a = 9 + 8 * n
        blocks += [(a, a + 1, "", "n"), (a + 1, a + 8, "jmp [6]" if n in (0, 3) else "", "g")]
    blocks += [(73, 79, "set 1 [5]", "g"), (79, 80, "", "g")]
    for a, b, lab, cls in blocks:
        s.box(X(a), 60, (b - a) * px, 30, cls, 2)
        if lab:
            s.text((X(a) + X(b)) / 2, 80, lab, 12, "t", "middle")
    s.text(X(0) + px / 2, 54, "pull", 12, "m", "middle")
    s.text(X(9) + px / 2, 54, "out", 12, "nt", "middle")
    s.text(X(33) + px / 2, 54, "out", 12, "nt", "middle")
    # ruler
    s.line(X(0), 110, X(80), 110, "ln")
    for t in range(0, 81):
        h = 8 if t % 8 == 1 else 4
        s.line(X(t), 110, X(t), 110 + h, "ln")
    for t in (1, 9, 17, 25, 33, 41, 49, 57, 65, 73):
        s.text(X(t), 134, str(t), 12, "m", "middle")
    s.text(X(80) + 8, 134, "ticks", 12, "m")
    # waveform: idle 1, start 0, 0x55 LSB first = 1,0,1,0,1,0,1,0, stop 1
    bits = [1, 0, 1, 0, 1, 0, 1, 0]
    hi, lo = 160, 190
    pts = [(X(0), hi), (X(1), hi), (X(1), lo)]
    level = 0
    for n, b in enumerate(bits):
        t = 9 + 8 * n
        y = hi if b else lo
        pts += [(X(t), hi if level else lo), (X(t), y)]
        level = b
    pts += [(X(73), hi if level else lo), (X(73), hi), (X(80), hi)]
    s.o.append(f'<polyline points="{" ".join(f"{x},{y}" for x, y in pts)}" fill="none" stroke="{C["B"]}" stroke-width="2.5"/>')
    s.text(8, 180, "TX", 13, "bt", bold=True)
    s.text(X(5), 210, "start", 12, "m", "middle")
    s.text(X(13), 210, "bit 0", 12, "m", "middle")
    s.text(X(37), 210, "bit 3", 12, "m", "middle")
    s.text(X(76.5), 210, "stop", 12, "m", "middle")
    # highlighted calculation
    s.line(X(33), 98, X(33), 196, "ln", "4 3")
    s.box(16, 232, 768, 82, "f", 6)
    s.text(32, 258, "Every data bit = out (1 tick) + jmp [6] (1 + 6 ticks) = 8 ticks, whatever the bit's value.", 14)
    s.text(32, 282, "Bit 3 starts at tick 9 + 8 × 3 = 33.  One tick = CLKDIV + 1 = 5 clocks.", 14)
    s.text(32, 304, "So the edge is at 33 × 5 = 165 clocks = 3.30 µs at 50 MHz, before the chip is ever run.", 14, "nt", bold=True)
    s.save("wu-tick-ruler.svg")


# ------------------------------------------------------------ 3. the pin-timing proof as a picture
def proof():
    s = Svg(330, "Data cannot add an edge instant",
            "Two copies of the whole chip run the same program with different data: copy A sends 0x55, copy B "
            "sends 0x0F. Allowed edge times, set by the program alone, are marked as dashed lines. Copy A changes "
            "its pin at most of them; copy B skips the ones where two neighbouring bits are equal. Neither copy "
            "ever changes its pin between the lines. The proof shows this holds for every program that decides "
            "the same way in both copies, for runs of any length, on all 15 protocol output pins.")
    s.title(16, 30, "Same program, different data: edges only on the program's lines")
    x0, w = 120, 640
    slots = 11  # start, 8 data bits, stop, idle
    X = lambda k: x0 + k * w / slots
    for k in range(slots + 1):
        s.line(X(k), 50, X(k), 230, "fr", "4 4")
    s.text(X(0), 246, "edge times fixed by the program", 13, "m")

    def wave(y, data, colour, name, sub):
        bits = [0] + [(data >> i) & 1 for i in range(8)] + [1, 1]
        hi, lo = y, y + 40
        pts, level, kept = [(x0 - 30, hi)], 1, []
        for k, b in enumerate(bits):
            if b != level:
                pts += [(X(k), hi if level else lo), (X(k), hi if b else lo)]
                kept.append(k)
            level = b
        pts.append((X(slots), hi if level else lo))
        s.o.append(f'<polyline points="{" ".join(f"{a},{c}" for a, c in pts)}" fill="none" stroke="{colour}" stroke-width="2.5"/>')
        for k in kept:
            s.o.append(f'<circle cx="{X(k)}" cy="{y + 20}" r="4" fill="{colour}"/>')
        s.text(16, y + 18, name, 14, "t", bold=True)
        s.text(16, y + 36, sub, 13, "m")
    wave(66, 0x55, C["N"], "Copy A", "data 0x55")
    wave(156, 0x0F, C["B"], "Copy B", "data 0x0F")
    s.text(X(2), 140, "B: no edge here, bits equal", 13, "bt", "middle")
    s.box(16, 262, 768, 56, "f", 6)
    s.text(32, 286, "Proved by induction on two copies of the whole chip, for runs of any length,", 14)
    s.text(32, 308, "on all 15 protocol output pins (SPI MISO excluded).", 14)
    s.save("wu-proof.svg")


# ------------------------------------------------------------ 3b. the three proofs and how they connect
def proofs():
    """The main timing proof and the two proofs that support it (write-up, "Proved"; owner's site review, 10 Dec)."""
    s = Svg(366, "The timing proof and the two proofs that support it",
            "Top: the main proof. Two copies of the whole chip run the same program with different data, and a solver "
            "proves that both can change a pin at the same instants only, for runs of any length, on all 15 protocol "
            "output pins. Below, two supporting proofs, each with an arrow up to the main one. Left: the manual matches "
            "the engine, so the tick rule the main proof and the timing tool rely on is the rule the hardware follows. "
            "Right: reflex, one program proved end to end, answering an input edge exactly 3 clocks later whatever the "
            "host and the other engines do.")
    s.title(16, 30, "One main proof, two that support it")
    # main proof
    s.box(150, 48, 500, 112, "n", 6)
    s.text(400, 72, "MAIN PROOF  ·  WHOLE CHIP", 12, "nt", "middle", True)
    s.title(400, 98, "The data cannot move a pin change", "t", "middle", 18)
    s.text(400, 122, "Two copies of the chip, same program, different data:", 14, "t", "middle")
    s.text(400, 142, "both can change a pin at the same instants only.", 14, "t", "middle")
    # supporting proofs
    for x, tag, head, lines, why in (
            (16, "SUPPORT  ·  ONE ENGINE", "The manual matches the engine",
             ("The engine's RTL follows a spec written", "from the manual, tick by tick, for any instruction."),
             "the tick rule is real"),
            (416, "SUPPORT  ·  ONE PROGRAM", "Reflex: an answer in exactly 3 clocks",
             ("The reflex program raises its output 3 clocks", "after its input falls. Host traffic cannot move it."),
             "one program, end to end")):
        s.box(x, 236, 368, 112, "b", 6)
        s.text(x + 184, 260, tag, 12, "bt", "middle", True)
        s.title(x + 184, 286, head, "t", "middle", maxw=352)
        for k, l in enumerate(lines):
            s.text(x + 184, 310 + 20 * k, l, 14, "t", "middle")
        cx = x + 184
        s.line(cx, 236, cx, 198)
        s.arrow(cx, 198, 290 if x < 400 else 510, 162)
        s.text(cx + (12 if x < 400 else -12), 222, why, 13, "m", "start" if x < 400 else "end")
    s.save("wu-proofs.svg")


# ------------------------------------------------------------ 4. verification ladder
def ladder():
    steps = [("Model", "from the manual", "the spec, in Python"),
             ("RTL", "Verilog design", "matches the model every clock"),
             ("Gates", "synthesised netlist", "2,813 of 2,813 points equal"),
             ("Layout", "routed chip", "read back from the GDS and proved equal to the RTL"),
             ("Board", "Basys 3 FPGA", "14 Dec: 13 passes, 13 failures")]
    s = Svg(200, "Verification ladder",
            "Each step is checked against the one before it: the Python model from the manual, the RTL against "
            "the model on every clock, the gate netlist against the RTL by equivalence checking (2,813 of 2,813 "
            "comparison points), the routed layout by sign-off checks and timed gate-level tests, and the same "
            "RTL on a Basys 3 FPGA board, where the 14 December session recorded 13 passes and 13 failures, all published.")
    s.title(16, 30, "Each step checked against the one before")
    bw, gap, y = 142, 14, 60
    for i, (head, sub, check) in enumerate(steps):
        x = 16 + i * (bw + gap)
        s.box(x, y, bw, 70, "n" if head == "Board" else "b", 6)
        s.title(x + bw / 2, y + 30, head, "t", "middle")
        s.text(x + bw / 2, y + 52, sub, 12, "t", "middle")
        for j, part in enumerate(_wrap(check, 20) if check else []):
            s.text(x + bw / 2, y + 96 + j * 17, part, 13, "m", "middle")
        if i < len(steps) - 1:
            s.arrow(x + bw + 1, y + 35, x + bw + gap - 1, y + 35)
    s.save("wu-ladder.svg")


def _wrap(text, n):
    out, line = [], ""
    for word in text.split():
        if line and len(line) + 1 + len(word) > n:
            out.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    return out + [line]


# ------------------------------------------------------------ 5. 68 decoders
ROUNDS = {
    "R3": "am230x can dali graycode i2c i2s ir_nec jtag mdio onewire_link ps2 rgb_led_ws281x sdcard_sd spi swd "
          "uart usb_signalling wiegand z80".split(),
    "D1": "aud cec lfast microwire morse rc_encode sda2506 seven_segment usb_power_delivery".split(),
    "D2": "dsi em4305 flexray ir_rc6 ir_sirc maple_bus sle44xx t55xx tdm_audio xy2-100".split(),
    "SW": "ac97 avr_pdi caliper dcf77 em4100 lpc miller ook sae_j1850_vpw sdq spdif stepper_motor tlc5620 parallel "
          "ieee488 mcs48 counter guess_bitrate numbers_and_state pwm signature timing".split(),
    "R4": "cjtag jitter pjdl qi st7735 swim ir_rc5".split(),
    "FU": ["ir_irmp"],
}


def coverage():
    """wu-coverage-68.svg: one square per sigrok logic decoder, labelled with the round that passed it blind.
    docs/site/results.py reads the names and round labels back from this file. Counts: sitenums blind-total (strict
    headline, HEADLINE_MODE), stranger/ROUND3-RESULTS.md (draws 1-2, sweep, round 3: 60) and ROUND4-RESULTS.md
    (7 counted; ir_irmp passed in the follow-up run after a harness fix, not counted)."""
    assert sum(len(v) for v in ROUNDS.values()) == 68 and len(set(sum(ROUNDS.values(), []))) == 68
    counted = 68 - len(ROUNDS["FU"])
    assert N["blind-total"] == N["blind-counted"] == f"{counted} of 68", "the figure draws the strict headline"
    head = f"{counted} of sigrok's 68 logic decoders passed blind"
    s = Svg(520, head,
            f"A grid of 68 squares, one per sigrok decoder that reads logic signals. {counted} are filled: each was "
            "written from the manual by a fresh AI agent and passed sigrok's decoder under the strict rules "
            f"({len(ROUNDS['D1'])} in draw 1, {len(ROUNDS['D2'])} in draw 2, {len(ROUNDS['SW'])} in the catalogue sweep, "
            f"{len(ROUNDS['R3'])} in round 3, {len(ROUNDS['R4'])} in round 4). 1 is outlined: ir_irmp was not judged by "
            "sigrok-cli in round 4 because of a harness fault, and passed with host help in a follow-up judged after "
            "the fix, not counted in round 4.")
    s.title(16, 30, head)
    cols, cw, ch, gx, gy = 7, 106, 34, 4, 4
    x0, y0 = 16 + (768 - (cols * cw + (cols - 1) * gx)) / 2, 52
    order = [(n, k) for k in ("D1", "D2", "SW", "R3", "R4", "FU") for n in ROUNDS[k]]
    tag = {"D1": "draw 1", "D2": "draw 2", "SW": "sweep", "R3": "round 3", "R4": "round 4", "FU": "follow-up"}
    for i, (name, k) in enumerate(order):
        x, y = x0 + (i % cols) * (cw + gx), y0 + (i // cols) * (ch + gy)
        if k == "FU":
            rect(s, x, y, cw, ch, C["BB"], C["B"], 1.5, "4 3", 3)
        else:
            rect(s, x, y, cw, ch, C["BB"], C["B"], 1.2, rx=3)
        s.text(x + cw / 2, y + 16, name, 12 if len(name) <= 14 else 10.5, "t", "middle")
        s.text(x + cw / 2, y + 29, tag[k], 10, "m", "middle")
    ly = y0 + 10 * (ch + gy) + 26
    rect(s, 40, ly - 13, 18, 16, C["BB"], C["B"], 1.2, rx=2)
    s.text(66, ly, f"{counted} counted passes", 14)
    rect(s, 300, ly - 13, 18, 16, C["BB"], C["B"], 1.5, "4 3", 2)
    s.text(326, ly, "1 follow-up pass, host help (ir_irmp)", 14)
    s.text(40, ly + 26, "ir_irmp passed in a follow-up judged after a harness fix, not counted in Round 4.", 13, "m")
    s.save("wu-coverage-68.svg")


def coverage_round5(phone=False):
    """wu-round5-68.svg (the submission summary, section 1; phone=True writes the three-column wu-round5-68-phone.svg
    the site shows below 820 px): one square per sigrok logic decoder, graded as Round 5
    counts it: a pass passes every judge, RTL included, with no host help. Grades and counts: sitenums ROUND5_ROWS and N
    (stranger/ROUND5-RESULTS.md). wu-coverage-68.svg stays as drawn: it records the earlier rounds, and
    docs/site/results.py reads its round labels."""
    rows = sorted(ROUND5_ROWS.items())
    passed, total = map(int, N["round5"].split(" of "))
    model_only = [d for d, (m, r, g) in rows if g == "fail" and m and not r]
    helped = [d for d, (_, _, g) in rows if g == "pass with host help"]
    assert len(rows) == total == 68 and sum(g == "pass" for _, (_, _, g) in rows) == passed
    assert len(model_only) == int(N["round5-fail"]) and len(helped) == int(N["round5-hosthelp"])
    head = f"Round 5: {passed} of sigrok's {total} logic decoders passed blind"
    cols = 3 if phone else 7
    nrows = -(-len(rows) // cols)
    Wd = 360 if phone else 800
    H = 52 + 22 * phone + nrows * 38 + (176 if phone else 96)
    s = Svg(H, head,
            f"A grid of {total} squares, one per sigrok decoder that reads logic signals, in alphabetical order. "
            f"{passed} are green: a fresh AI agent wrote each transmitter without examples or decoder code, and it passed "
            "every judge, the RTL included, with no host help. "
            f"{len(model_only)} have a pink outline and a pink cross: {' and '.join(model_only)} passed on the model and in sigrok-cli "
            "but failed on the RTL, whose bench did not apply the reset strap the model bench applied. "
            f"{len(helped)} has an orange outline and an orange plus: {' and '.join(helped)} passed every judge with host help, so it "
            "is not counted.", W=Wd)
    if phone:
        s.title(16, 30, f"Round 5: {passed} of {total} sigrok")
        s.title(16, 52, "decoders passed blind")
    else:
        s.title(16, 30, head)
    # Owner, 15 Dec: the three states must read apart at a glance, colour-blind readers included. The two exceptions
    # keep a tinted fill, a solid outline in a hue far from the pass colour (orange, cyan) and a mark (cross, plus), so
    # they differ in lightness, hue and shape. Owner, 15 Dec (later): pass tiles in the site's pink, and the pixel look
    # of the block diagram: square corners, 1.5 to 2 px outlines, tags and marks in the pixel face and on a 2 px grid.
    # Owner, 15 Dec (last): the nine-protocol squares' code: pass green, FAIL pink, the odd case (host help) orange.
    GREEN, GREEN_BG, PINK, PINK_BG, ORANGE, ORANGE_BG = "#7FD99A", "#15301E", "#FF7AC8", "#3A2232", C["T"], "#3D2812"
    PLUS = ("..#..", "..#..", "#####", "..#..", "..#..")
    CROSS = ("#...#", ".#.#.", "..#..", ".#.#.", "#...#")
    def tile(x, y, w, h, kind):
        if kind == "model":
            rect(s, x, y, w, h, PINK_BG, PINK, 2)
        elif kind == "help":
            rect(s, x, y, w, h, ORANGE_BG, ORANGE, 2)
        else:
            rect(s, x, y, w, h, GREEN_BG, GREEN, 1.5)
    def mark(x, y, kind, px=2):
        """A 5 by 5 pixel cross (RTL fail) or plus (host help) with its top left corner at (x, y)."""
        colour, rows_ = (PINK, CROSS) if kind == "model" else (ORANGE, PLUS)
        s.o.append(f'<g fill="{colour}" shape-rendering="crispEdges">' + "".join(
            f'<rect x="{x + i * px}" y="{y + j * px}" width="{px}" height="{px}"/>'
            for j, r in enumerate(rows_) for i, c in enumerate(r) if c == "#") + "</g>")
    s.o.append(f"<style>.cg{{fill:{GREEN}}}.cp{{fill:{PINK}}}.co{{fill:{ORANGE}}}</style>")
    cw, ch, gx, gy = 106, 34, 4, 4
    x0, y0 = 16 + (Wd - 32 - (cols * cw + (cols - 1) * gx)) / 2, 52 + 22 * phone
    for i, (name, (_, _, grade)) in enumerate(rows):
        x, y = x0 + (i % cols) * (cw + gx), y0 + (i // cols) * (ch + gy)
        kind = "model" if name in model_only else "help" if name in helped else "pass"
        tile(x, y, cw, ch, kind)
        if kind != "pass":
            mark(x + cw - 14, y + 4, kind)
        tag = {"model": "RTL fail", "help": "host help", "pass": "pass"}[kind]
        s.text(x + cw / 2, y + 16, name, 12 if len(name) <= 14 else 10.5, "t", "middle")
        s.pix(x + cw / 2, y + 29, tag, 9, {"model": "cp", "help": "co", "pass": "cg"}[kind], "middle")
    ly = y0 + nrows * (ch + gy) + 26
    if phone:
        for k, (kind, words) in enumerate((("pass", f"{passed} pass every judge"),
                                           ("model", f"{len(model_only)} pass on the model, fail on the RTL"),
                                           ("help", f"{len(helped)} needed host help"))):
            y = ly + k * 26
            tile(16, y - 13, 22, 18, kind)
            if kind != "pass":
                mark(22, y - 9, kind)
            s.text(46, y, words, 13)
        y = ly + 3 * 26 + 4
        for line in _wrap(f"Pink: {' and '.join(model_only)} failed on the RTL because their test bench left one reset pin unset.", 50) + \
                    _wrap(f"Orange: {' and '.join(helped)} passed every judge but leaned on the host, so it is not counted.", 50):
            s.text(16, y, line, 12, "m")
            y += 17
        s.save("wu-round5-68-phone.svg")
        return
    tile(40, ly - 13, 22, 18, "pass")
    s.text(70, ly, f"{passed} pass every judge", 14)
    tile(262, ly - 13, 22, 18, "model"); mark(268, ly - 9, "model")
    s.text(292, ly, f"{len(model_only)} pass on the model, fail on the RTL", 14)
    tile(560, ly - 13, 22, 18, "help"); mark(566, ly - 9, "help")
    s.text(590, ly, f"{len(helped)} needed host help", 14)
    s.text(40, ly + 26, f"Pink: {' and '.join(model_only)} failed on the RTL because their test bench left one reset pin unset.", 13, "m")
    s.text(40, ly + 46, f"Orange: {' and '.join(helped)} passed every judge but leaned on the host, so it is not counted.", 13, "m")
    s.save("wu-round5-68.svg")


# ------------------------------------------------------------ 6. board charts
def outline(s, X, base, scale, start, width, total):
    """Pink step outline of the expected bar heights for an even spread over [start, start + width] (board.expected)."""
    lo, _ = measured_band(start, width)
    d = f"M{X(lo):.1f} {base}" + "".join(f"V{base - e * scale:.1f}H{X(v):.1f}" for v, e in sorted(expected(start, width, total).items()))
    s.o.append(f'<path d="{d}V{base}" fill="none" stroke="{C["N"]}" stroke-width="2"/>')


def board_reflex(phone=False):
    """The reflex histograms against what the prediction looks like through a 5 ns sampler (wu-board-reflex.svg, and
    wu-board-reflex-phone.svg: the same chart 340 wide with each label above its row, for phones).

    Bin j holds delays in ((j-1)*5, j*5] ns (sw/pemu/boardprobe.py, band()). A delay spread evenly over one clock (20 ns)
    therefore fills a band one clock + one sample = 25 ns wide on the sample grid (board.measured_band), with the bar
    heights board.expected gives (pink outline). During program-memory writes the proof allows an edge one clock later:
    the same rule gives the blue-grey band. The position is the board's pad and wire delay, fitted on the no-traffic run
    (docs/board-probe.md says so; the drawing does not). Every bar is checked to lie inside a drawn band.

    Type (judge panel round 8, judge 4): every label is at least 14 units in a drawing shown at 0.95 of its size or more
    (docs/site/report.css gives it the full column), so no label renders under 12 px. No legend: the bands are labelled
    where they are."""
    r = json.load(open(os.path.join(DATA, "reflex.json")))
    TS, CLK = 5, 20
    start = r["bands"]["none"]["start_ns"]                     # 60 ns + the fitted pad delay, one position for all rows
    modes = [("none", "No host traffic", "5,000 edges"),
             ("hammer", "Host talking to the chip", "5,000 edges"),
             ("imem", "Host rewriting a program", "20,000 edges")]
    width = 340 if phone else 800
    step, top = (140, 78) if phone else (118, 60)
    base = top + 3 * step                                      # y of the axis ticks
    s = Svg(base + (106 if phone else 62), "Reflex delay measured on the board",
            "Histograms of the delay from the input falling to the answer rising, measured on the Basys 3 board with a "
            "XIAO RP2040 sampling every 5 ns, so each bar is one 5 ns sample. A delay spread over one clock (20 ns) shows "
            "through that sampler as a band one clock plus one sample wide, 25 ns, drawn in pink with the expected bar "
            "heights outlined. With no traffic, with the host talking to the chip, and with the host rewriting a "
            "program, every edge lies in that band and the bars match the outline. During the program rewrite, "
            "8 of 20,000 edges came exactly one clock later; they lie in a second band by the same rule, the one case the "
            "proof allows.", W=width)
    if phone:
        s.title(16, 28, "The response window")
        s.title(16, 48, "is one clock wide")
    else:
        s.title(16, 30, "The response window is one clock wide")
    x0, x1 = (16, 324) if phone else (236, 776)
    lo, hi = 65, 120
    X = lambda ns: x0 + (ns - lo) / (hi - lo) * (x1 - x0)
    PINK_FILL, ALLOW = "#4A2A40", "#2E2640"
    pa, pb = measured_band(start, CLK)
    la, lb = measured_band(start + CLK, CLK)
    for i, (key, name, n) in enumerate(modes):
        y = top + i * step + (30 if phone else 0)
        hist = dict(r["results"][key]["hist"])
        total = r["results"][key]["events"]
        if phone:
            s.text(16, y - 10, name, 15, "t", bold=True)
            s.text(324, y - 10, n, 14, "m", "end")
        else:
            s.text(16, y + 40, name, 16, "t", bold=True)
            s.text(16, y + 62, n, 14, "m")
        bands = [(pa, pb)] + ([(la, lb)] if key == "imem" else [])
        if key == "imem":
            rect(s, X(la), y, X(lb) - X(la), 82, ALLOW)
        rect(s, X(pa), y, X(pb) - X(pa), 82, PINK_FILL, C["N"], 1.5)
        scale = 80 / (0.27 * total)
        for j, c in hist.items():
            assert any(p <= (j - 1) * TS and j * TS <= q for p, q in bands), (key, j, c)
            h = max(c * scale, 3)
            rect(s, X(j * TS - TS) + 2, y + 82 - h, X(TS) - X(0) - 4, h, C["B"])
        outline(s, X, y + 82, scale, start, CLK, total)
        s.line(x0, y + 82, x1, y + 82, "fr")
        if key == "none":                                      # the bands are labelled where they are, in plain words
            lx = X(pb) + 10
            s.text(lx, y + 20, "Pink: predicted" if phone else "Pink box: predicted, one clock", 14, "nt")
            s.text(lx, y + 40, "Lavender: measured" if phone else "Lavender bars: measured", 14, "bt")
            if not phone:
                s.text(lx, y + 60, "Box drawn 5 ns wider: the timer's step", 13, "m")
        if key == "imem":
            mid = (X(pb) + X(lb)) / 2
            s.text(mid, y + 22, "8 edges,", 14, "t", "middle")
            s.text(mid, y + 40, "one clock later:", 14, "t", "middle")
            s.text(mid, y + 58, "the proof allows it", 14, "t", "middle")
    ay = base + (30 if phone else 0) - 3
    for ns in range(70, 121, 10):
        s.line(X(ns), ay, X(ns), ay + 5, "fr")
        s.text(X(ns), ay + 22, f"{ns}", 14, "m", "middle")
    s.text((x0 + x1) / 2, ay + 46, "delay from input to answer, in ns" if phone else "delay from input to answer, in nanoseconds", 14, "m", "middle")
    if phone:
        s.text(16, ay + 70, "Pink box drawn 5 ns wider: the timer's step", 13, "m")
    s.save("wu-board-reflex-phone.svg" if phone else "wu-board-reflex.svg")


def board_bridge():
    b = json.load(open(os.path.join(DATA, "bridge.json")))
    r = json.load(open(os.path.join(DATA, "reflex.json")))
    hist = b["result"]["hist"]
    total = sum(c for _, c in hist)
    pad = r["bands"]["none"]["start_ns"] - 60                  # the reflex run's fitted pad delay places the window
    start, width = 1982 * 20 + pad, 120
    s = Svg(380, "Bridge latency measured on the board",
            "Histogram of 5,000 DMX frames: the delay from the last kept DMX slot's start bit to the LED strip's "
            "first rising edge, sampled every 5 ns. The predicted window, 1,982 to 1,988 clocks (120 ns), shows through "
            "a 5 ns sampler as a band one sample wider, 125 ns, drawn in pink with the expected bar heights outlined. "
            "Every frame falls inside it. Its position is the board's pad delay, fitted on the reflex run.")
    s.title(16, 30, "Bridge latency on the board: 5,000 of 5,000 frames in the predicted window")
    x0, x1 = 70, 770
    lo, hi = 39630, 39810
    X = lambda ns: x0 + (ns - lo) / (hi - lo) * (x1 - x0)
    base = 260
    pa, pb = measured_band(start, width)
    rect(s, X(pa), 62, X(pb) - X(pa), base - 62, "#4A2A40", C["N"], 1.5)
    scale = 160 / 240
    for k, c in hist:
        assert pa <= k * 5 - 5 and k * 5 <= pb, (k, c)
        rect(s, X(k * 5 - 5) + 1, base - c * scale, X(5) - X(0) - 2, c * scale, C["B"])
    outline(s, X, base, scale, start, width, total)
    s.line(x0, base, x1, base, "fr")
    for ns in range(39640, 39811, 20):
        s.line(X(ns), base, X(ns), base + 5, "fr")
        s.text(X(ns), base + 20, f"{ns / 1000:.2f}", 12, "m", "middle")
    s.text((x0 + x1) / 2, base + 40, "latency (µs, 5 ns samples)", 13, "m", "middle")
    rect(s, 16, 319, 22, 13, "#4A2A40", C["N"], 1.5)
    s.text(46, 330, "predicted: 1,982-1,988 clocks (120 ns) + one 5 ns sample; pink outline: the expected bars", 13, "t")
    s.text(16, 356, "Measured width 119.7 ± 1.7 ns. Position: the board's pad delay, fitted on the reflex run (12.4 ns).", 13, "m")
    s.save("wu-board-bridge.svg")


# ------------------------------------------------------------ 8. the claim (opening figure)
def claim(dark=False, hero=False):
    """hero=True writes wu-claim-hero.svg for the landing page's right column: the dark drawing, 600 units wide with
    shorter labels and no footnotes (the page's caption carries them), so its text stays readable at half the page.
    Two panels on white (wu-claim.svg, for the markdown) or in the site's dark colours (wu-claim-dark.svg, same data): a transmitter that branches on each bit (edges move with the data) above the shipped
    uart_tx (edges vanish, none moves). Data: docs/site/scrolly-uart.json, recorded on the reference model by
    docs/site/scrolly_trace.py; the top program is docs/site/scrolly_branchy.pasm (not shipped)."""
    d = json.load(open(os.path.join(HERE, "..", "site", "scrolly-uart.json")))
    grid, ns = d["write_ticks"], d["clocks_per_tick"] * 1e9 / d["clk_hz"]
    INK, DIM, RULE, RED, ORANGE, PINK, BG = "#1A1420", "#5F5868", "#B9B3C2", "#C62828", "#B85400", "#B0126B", "#fff"
    if dark:   # report.css tokens: text, muted, guide, fail, s1, s2 on card
        INK, DIM, RULE, RED, ORANGE, PINK, BG = "#E9E7EC", "#ABA6B2", "#4A4452", "#FF8095", "#FFAA55", "#FF7AC8", "#1C1920"
    Wd, Hd, L, R = (600, 446, 84, 546) if hero else (800, 520, 112, 780)
    X = lambda tick: L + (R - L) * (tick + 3) / 84
    o = []
    # Owner, 15 Dec: the site's dark drawing (summary and write-up pages) takes the block diagram's pixel look: title,
    # panel heads and byte labels in the embedded pixel face, no bold. The white markdown drawing and the landing
    # page's hero keep their faces.
    pixel = dark and not hero
    T = lambda x, y, s, size=14, fill=INK, anchor="start", bold=False: o.append(
        f'<text x="{x:.1f}" y="{y}" font-size="{size}" fill="{fill}"' + (f' text-anchor="{anchor}"' if anchor != "start" else "")
        + (' font-weight="700"' if bold else "") + f'>{s}</text>')
    if pixel:
        plain = T
        def T(x, y, s, size=14, fill=INK, anchor="start", bold=False, pix=False):
            if not pix:
                return plain(x, y, s, size, fill, anchor, bold)
            o.append(f'<text x="{x:.1f}" y="{y}" font-family="{PIX}, system-ui, sans-serif" font-size="{size}" fill="{fill}" '
                     f'letter-spacing="1"' + (f' text-anchor="{anchor}"' if anchor != "start" else "") + f'>{s}</text>')
    else:
        _T = T
        T = lambda x, y, s, size=14, fill=INK, anchor="start", bold=False, pix=False: _T(x, y, s, size, fill, anchor, bold)

    def wave(levels, hi, colour):
        pts, level = f"M{X(-3):.1f} {hi}", 1
        for n, v in enumerate(levels):
            if v != level:
                pts += f"H{X(n):.1f}V{hi if v else hi + 36}"
                level = v
        o.append(f'<path d="{pts}H{R}" fill="none" stroke="{colour}" stroke-width="2.5"/>')

    def panel(top, runs, colours):
        for tick in grid:
            o.append(f'<path d="M{X(tick):.1f} {top}V{top + 132}" stroke="{RULE}" stroke-dasharray="4 4"/>')
            T(X(tick), top + 150, tick, 18 if hero else 12, DIM, "middle")
        T(L - 14, top + 150, "tick", 18 if hero else 12, DIM, "end")
        for k, (r, colour) in enumerate(zip(runs, colours)):
            hi = top + 12 + k * 64
            wave(r["level"], hi, colour)
            T(16, hi + 24, f'0x{r["byte"]:02X}', 20 if hero else 15, INK, bold=not pixel, pix=True)

    if pixel:
        T(16, 30, "DIFFERENT DATA. SAME EDGE TIMES.", 16, ORANGE, pix=True)
    else:
        T(16, 30, "UART timing for two bytes" if hero else "Different data. Same edge times.", 24 if hero else 20, bold=True)
    # 1. the usual way
    base = d["baseline"]["runs"]
    worst = max(max(r["late"]) for r in base)
    if pixel:
        T(16, 62, "THE USUAL WAY: THE PROGRAM TESTS EACH BIT AND BRANCHES", 12, RED, pix=True)
    else:
        T(16, 62, "Branching example" if hero else "The usual way: the program tests each bit and branches", 20 if hero else 15, RED, bold=True)
    panel(78, base, (RED, RED))
    level = lambda run, t: run["level"][t] if t < len(run["level"]) else 1
    for k, r in enumerate(base):
        hi = 78 + 12 + k * 64
        t = 0
        while t < 81:   # red where the wire is not at the level the same byte should give (owner, 19 Dec)
            t0 = t
            while t < 81 and level(r, t) != level(d["runs"][k], t):
                t += 1
            if t > t0:
                o.append(f'<rect x="{X(t0):.1f}" y="{hi - 1.25}" width="{X(t) - X(t0):.1f}" height="38.5" fill="{RED}" fill-opacity="0.3"/>')
            t += 1
        for tick, late in zip(r["edges"], r["late"]):
            if late:
                if not hero and (k == 1 or late == worst):
                    T(X(tick) + 8, hi + 54 if k == 0 else hi + 23, f"+{late * ns:.0f} ns", 12, RED)
    T(R, 62, f"edges up to {worst * ns:.0f} ns late" + ("" if hero else ", depending on the data"), 18 if hero else 13, RED, "end")
    # 2. Chronium
    a, b = d["runs"]
    kept = set(b["edges"])
    gone, moved = len(set(a["edges"]) - kept), len((kept | set(a["edges"])) - set(grid))
    if pixel:
        T(16, 276, "CHRONIUM: THE SHIPPED TRANSMITTER", 12, ORANGE, pix=True)
    else:
        T(16, 276, "Chronium UART" if hero else "Chronium: the shipped transmitter", 20 if hero else 15, ORANGE, bold=True)
    panel(292, (a, b), (ORANGE, PINK))
    for tick in a["edges"]:
        if tick not in kept:
            y = 292 + 12 + 64 + (0 if b["level"][tick] else 36)
            o.append(f'<rect x="{X(tick) - 5:.1f}" y="{y - 5}" width="10" height="10" fill="{BG}" stroke="{PINK}" stroke-width="2"/>')
    T(R, 276, f"{gone} edges gone, {moved} moved", 18 if hero else 13, ORANGE, "end")
    if not hero:
        o.append(f'<rect x="16" y="{468 - 9}" width="10" height="10" fill="{BG}" stroke="{PINK}" stroke-width="2"/>')
        T(34, 468, "no edge here: neighbouring bits are equal. The dashed lines are the ticks the program fixes.", 13, DIM)
        T(16, 496, "You can work out every edge time before the chip runs. The data only decides which edges appear.", 14, INK, bold=True)
    title = STORY_SHORT
    desc = (f"Two bytes, 0x{a['byte']:02X} and 0x{b['byte']:02X}, sent by two programs on the reference model. Top: a transmitter that tests "
            f"each bit and branches (not a shipped program; the assembler flags it); its edges land up to {worst * ns:.0f} ns after the "
            f"dashed tick lines, depending on the data. Bottom: the shipped Chronium transmitter; {gone} edges vanish with the second byte "
            f"and {moved} move.")
    with open(os.path.join(HERE, "wu-claim-hero.svg" if hero else "wu-claim-dark.svg" if dark else "wu-claim.svg"), "w") as f:
        f.write(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {Wd} {Hd}" width="{Wd}" height="{Hd}" '
                f'font-family="system-ui, -apple-system, Segoe UI, Helvetica, Arial, sans-serif" role="img">'
                f'<title>{title}</title><desc>{desc}</desc>' + (f"<style>{PIX_FACE}</style>" if pixel else "")
                + f'<rect width="{Wd}" height="{Hd}" fill="{BG}"/>' + "".join(o) + "</svg>\n")


# ------------------------------------------------------------ 9. WS2812 pulse widths against the datasheet
def ws2812_windows():
    # Baseline: the first firmware on the board, 9 Dec (test/board/2026-12-09-capture/witness.json), judged
    # against the WS2812 +-150 ns windows. Chronium today: the shipped sw/programs/ws2812.pasm (11-tick bits),
    # timed on the board in the 14 Dec live-reload run (test/board/2026-12-14-lab/swap3/witness.json; XIAO
    # RP2040 checker, 10 ns steps, no LED attached) against the WS2812B V5 windows. That checker times all
    # lows as one range, so the two low rows share one bar.
    base = os.path.join(HERE, "..", "..", "test", "board")
    old = [l for l in json.load(open(os.path.join(base, "2026-12-09-capture", "witness.json")))["limits"]
           if l["param"].startswith("WS2812 T")]
    swap = json.load(open(os.path.join(base, "2026-12-14-lab", "swap3", "witness.json")))
    new = {l["param"].split()[1]: l for l in swap["limits"] if l["param"].startswith("WS2812 T")}
    bits = json.load(open(os.path.join(base, "2026-12-14-lab", "swap3", "checker.json")))["ws"]["bits"]
    v5 = {"T0H": new["T0H"], "T1H": new["T1H"], "T0L": new["TL"], "T1L": new["TL"]}
    lo = new["TL"]["measured"]
    s = Svg(400, "WS2812 pulse widths on the board: first firmware against the shipped program",
            "Four rows, one per WS2812 pulse: 0-bit high, 1-bit high, 0-bit low, 1-bit low. Each row shows the "
            "WS2812B V5 datasheet window (filled) and the earlier plus or minus 150 ns window (dashed). Upper mark: "
            "the first firmware on the board on 9 December; both low times were outside the plus or minus 150 ns "
            "windows. Lower bar: the shipped program, timed on the board on 14 December during the live-reload run "
            f"({bits:,} bits, no LED attached): highs {new['T0H']['measured']['min']:.0f} to "
            f"{new['T0H']['measured']['max']:.0f} ns and {new['T1H']['measured']['min']:.0f} to "
            f"{new['T1H']['measured']['max']:.0f} ns, every low {lo['min']:.0f} to {lo['max']:.0f} ns (both lows "
            "timed as one range), all inside the V5 windows.")
    s.title(16, 30, "WS2812 on the board: first firmware vs the shipped program")
    x0, x1 = 150, 690
    X = lambda ns: round(x0 + (ns - 100) / 1000 * (x1 - x0), 1)
    step = 64
    for i, l in enumerate(old):
        key = l["param"].split()[1].rstrip(",")
        y = 54 + i * step
        s.text(16, y + 20, key, 14, "t", bold=True)
        s.text(16, y + 37, l["param"].split(", ")[1], 12, "m")
        w = v5[key]
        rect(s, X(w["lo"]), y, X(w["hi"]) - X(w["lo"]), 44, C["BB"], "none")
        rect(s, X(l["lo"]), y + 1, X(l["hi"]) - X(l["lo"]), 42, "none", C["B"], 1.5, dash="5 4")
        m = l["measured"]
        mid = (m["min"] + m["max"]) / 2
        bad = l["verdict"] != "PASS"
        s.line(X(mid), y + 3, X(mid), y + 21, "ln")
        s.o.append(f'<path d="M{X(mid) - 6},{y + 3} h12 M{X(mid) - 6},{y + 21} h12" stroke="{C["I"]}" stroke-width="1.5"/>')
        left = mid > 800 or key == "T1L"  # T1L: keep the label clear of the low bar
        s.text(X(mid) + (-10 if left else 10), y + 17, f"{mid:.0f} ns" + (", outside ±150" if bad else ""), 12, "t",
               "end" if left else "start", bold=bad)
        if key in ("T0H", "T1H"):
            n = new[key]["measured"]
            rect(s, X(n["min"]), y + 27, max(X(n["max"]) - X(n["min"]), 3), 12, C["N"])
            s.text(X(n["max"]) + 10, y + 37, f"{n['min']:.0f} to {n['max']:.0f} ns", 12, "nt")
    # every low as one range (the checker does not split T0L from T1L): the same bar in both low rows, bracketed
    for i in (2, 3):
        rect(s, X(lo["min"]), 54 + i * step + 27, X(lo["max"]) - X(lo["min"]), 12, C["N"])
    bx, ya, yb = X(lo["max"]) + 8, 54 + 2 * step + 33, 54 + 3 * step + 33
    s.o.append(f'<path d="M{bx - 4},{ya} h4 V{yb} h-4" fill="none" stroke="{C["N"]}" stroke-width="1.5"/>')
    s.text(bx + 8, (ya + yb) / 2 - 2, f"{lo['min']:.0f} to {lo['max']:.0f} ns,", 12, "nt")
    s.text(bx + 8, (ya + yb) / 2 + 14, "every low (one range)", 12, "nt")
    ax = 54 + 4 * step + 16
    for ns in range(200, 1001, 200):
        s.text(X(ns), ax, f"{ns}", 12, "m", "middle")
    s.text(X(1000) + 22, ax, "ns", 12, "m")
    ly = ax + 28
    rect(s, 16, ly - 13, 22, 14, C["BB"], "none")
    s.text(46, ly, "WS2812B V5 window", 13, "m")
    rect(s, 216, ly - 13, 22, 14, "none", C["B"], 1.5, dash="5 4")
    s.text(246, ly, "earlier ±150 ns window (9 Dec verdict)", 13, "m")
    ly += 24
    s.line(27, ly - 14, 27, ly + 2, "ln")
    s.text(46, ly, "first firmware, board, 9 Dec", 13, "m")
    rect(s, 216, ly - 11, 22, 12, C["N"])
    s.text(246, ly, "shipped program, timed on the board in the live-reload run, 14 Dec; no LED attached", 13, "m")
    s.save("wu-ws2812.svg")


# ------------------------------------------------------------ flow diagrams (write-up pass 7)
def blind_flow():
    """wu-blind-flow.svg: how one new-protocol attempt is made and judged. Counts are sitenums values."""
    s = Svg(210, "How a new-protocol test runs",
            "A fresh AI agent gets the manual, example programs and the decoder's source, and writes a transmitter "
            f"program. The program runs on the Python model ({N['blind-counted']} decode), on the RTL through its SPI pins "
            f"({N['rtl-all68']}) and, for 37 of them, on an FPGA board ({N['round7c']} in Round 7c, both judges). sigrok's own decoder "
            "reads the waveform. If it recovers the bytes that were sent, the attempt passes. If not, it fails.")
    s.title(16, 30, "One new-protocol test")
    s.box(16, 60, 172, 120, "g", 6)
    s.label(16, 60, 172, 120, "Fresh AI agent", ("manual, examples,", "decoder source"))
    s.arrow(190, 120, 222, 120)
    s.box(226, 60, 120, 120, "n", 6)
    s.label(226, 60, 120, 120, "Program", ("a transmitter",), "nt")
    s.arrow(348, 120, 380, 120)
    s.box(384, 60, 172, 120, "b", 6)
    s.label(384, 60, 172, 120, "Runs on", (f"model: {N['blind-counted']}", f"RTL: {N['rtl-all68']}", f"board: {N['round7c']}"), "bt")
    s.arrow(558, 120, 590, 120)
    s.box(594, 60, 190, 120, "g", 6)
    s.label(594, 60, 190, 120, "sigrok's decoder", ("recovers the message?", "PASS or FAIL"))
    s.save("wu-blind-flow.svg")


def blind_flow_round5():
    """wu-blind-flow-r5.svg (the submission summary, section 1): one blind attempt and where it ran, with Round 5's
    model and RTL counts and Round 8's board count. Counts are sitenums values. wu-blind-flow.svg stays as drawn: the
    write-up shows it beside its table of the earlier rounds."""
    s = Svg(284, "How a blind transmitter is judged",
            "A fresh AI agent gets a protocol, the manual and the programming tools, and writes a transmitter program. "
            f"In Round 5 sigrok's decoder read the message from {N['round5-model']} programs on the Python model and "
            f"{N['round5-rtl']} on the RTL; {N['round5']} passed every judge with no host help. In Round 8, {N['round8']} "
            "earlier blind transmitters decoded from the pins of an FPGA board, by both judges, with send() carried by the "
            f"chip's packet RAM and DMA. With send() over USB word by word the same 37 gave {N['round6'].split()[0]} in "
            f"Round 6, {N['round7c'].split()[0]} in Round 7c and {N['round7d'].split()[0]} in Round 7d.")
    s.title(16, 30, "One blind test")
    s.box(16, 60, 166, 120, "g", 6)
    s.label(16, 60, 166, 120, "Fresh AI agent", ("manual and", "programming tools"))
    s.arrow(184, 120, 212, 120)
    s.box(216, 60, 112, 120, "n", 6)
    s.label(216, 60, 112, 120, "Program", ("a transmitter",), "nt")
    s.arrow(330, 120, 358, 120)
    s.box(362, 60, 228, 120, "b", 6)
    s.label(362, 60, 228, 120, "Runs on", (f"model, Round 5: {N['round5-model']}", f"RTL, Round 5: {N['round5-rtl']}",
                                           f"board, Round 8: {N['round8']}"), "bt")
    s.arrow(592, 120, 620, 120)
    s.box(624, 60, 160, 120, "g", 6)
    s.label(624, 60, 160, 120, "sigrok's decoder", ("recovers the", "message? PASS/FAIL"))
    s.text(16, 214, f"Round 5: {N['round5']} pass every judge, the RTL included, with no host help.", 14)
    s.text(16, 238, "Round 8: the chip's packet RAM and DMA carried send(), so the host no longer fed each word.", 13, "m")
    s.text(16, 258, f"With send() over USB, word by word, the same 37 gave {N['round6'].split()[0]} in Round 6, "
                    f"{N['round7c'].split()[0]} in Round 7c and {N['round7d'].split()[0]} in Round 7d.", 13, "m")
    s.save("wu-blind-flow-r5.svg")


def timing_flow():
    """wu-timing-flow.svg: what the assembler's timing tool does with a program. Counts are sitenums values."""
    s = Svg(250, "What the timing tool does with a program",
            "A program goes into the timing tool in the assembler. If no branch or wait reads data, the program is not "
            f"flagged and the proof applies: data cannot move an edge. {N['timing-fixed']} of the {N['timing-writers']} shipped "
            f"programs that drive pins are in this group. Otherwise the tool flags the program and names each line where "
            f"data can move an edge. {N['timing-flagged']} of the {N['timing-writers']} are flagged.")
    s.title(16, 30, "The timing check")
    s.box(16, 105, 130, 80, "n", 6)
    s.label(16, 105, 130, 80, "Program", (), "nt")
    s.arrow(148, 145, 196, 145)
    s.box(200, 105, 180, 80, "g", 6)
    s.label(200, 105, 180, 80, "Timing tool", ("in the assembler",))
    s.arrow(382, 130, 446, 92)
    s.arrow(382, 160, 446, 198)
    s.box(450, 50, 334, 84, "b", 6)
    s.label(450, 50, 334, 84, f"Not flagged: {N['timing-fixed']} of {N['timing-writers']}", ("no branch or wait reads data,", "so data cannot move an edge"), "bt")
    s.box(450, 156, 334, 84, "g", 6)
    s.label(450, 156, 334, 84, f"Flagged: {N['timing-flagged']} of {N['timing-writers']}", ("names each line where", "data can move an edge"))
    s.save("wu-timing-flow.svg")


def neural_net():
    """wu-neural-net.svg: the recogniser's integer network drawn from its real weights (sw/pemu/nn/recogniser.json:
    W1 16 x 83, W2 7 x 16). Every line is one weight: pink positive, lavender negative, opacity by size.
    Engines from sw/pemu/nn/firmware.py CHIP: E0 captures, E1 builds the features and votes, E2 runs the network."""
    rec = json.load(open(os.path.join(HERE, "..", "..", "sw", "pemu", "nn", "recogniser.json")))
    W1, W2 = rec["W1"], rec["W2"]
    names = {"NRZ": "NRZ", "MANCH": "Manchester", "PULSE": "Pulse", "PWMBIT": "PWM bit",
             "ONEWIRE": "One-wire", "PERIODIC": "Periodic", "UNKNOWN": "Not sure"}
    labels = [names[c] for c in rec["classes"]]
    s = Svg(466, "The recogniser network, drawn from its real weights",
            f"Engine 0 captures up to {rec['window_runs']} pulse widths from an unknown wire. Engine 1 turns them into "
            f"{len(W1[0])} features. Engine 2 runs the network: {len(W1[0])} inputs, {len(W1)} hidden units and "
            f"{len(W2)} outputs, one per answer: " + ", ".join(labels) + ". Every line is one of the network's real "
            f"weights, pink for positive and lavender for negative, fainter for smaller. Engine 1 then votes over "
            f"{rec['params']['K']} windows.")
    s.title(16, 30, "The network, drawn from its real weights")
    top, bot = 70, 360
    xi, xh, xo = 170, 340, 480
    yi = [top + (bot - top) * k / (len(W1[0]) - 1) for k in range(len(W1[0]))]
    yh = [top + 12 + (bot - top - 24) * k / (len(W1) - 1) for k in range(len(W1))]
    yo = [top + 25 + (bot - top - 50) * k / (len(W2) - 1) for k in range(len(W2))]
    m1 = max(abs(w) for r in W1 for w in r); m2 = max(abs(w) for r in W2 for w in r)
    lines = []
    for j, row in enumerate(W1):
        for k, w in enumerate(row):
            if w:
                lines.append((abs(w) / m1, xi, yi[k], xh, yh[j], w, 0.7))
    for o, row in enumerate(W2):
        for j, w in enumerate(row):
            if w:
                lines.append((abs(w) / m2, xh, yh[j], xo, yo[o], w, 1.4))
    for a, x1, y1, x2, y2, w, sw in sorted(lines):
        col = C["N"] if w > 0 else C["B"]
        s.o.append(f'<line x1="{x1}" y1="{y1:.1f}" x2="{x2}" y2="{y2:.1f}" stroke="{col}" stroke-width="{sw}" '
                   f'stroke-opacity="{0.06 + 0.7 * a:.2f}"/>')
    # nodes as pixels: square, crisp, no rounding (the site's pixel look)
    sq = lambda x, y, d, fill, stroke=None, sw=0: s.o.append(
        f'<rect x="{x - d / 2:.1f}" y="{y - d / 2:.1f}" width="{d}" height="{d}" fill="{fill}"'
        + (f' stroke="{stroke}" stroke-width="{sw}"' if stroke else "") + ' shape-rendering="crispEdges"/>')
    for y in yi:
        sq(xi, y, 3, C["I"])
    for y in yh:
        sq(xh, y, 10, C["P"], C["I"], 2)
    for y, l in zip(yo, labels):
        sq(xo, y, 12, C["P"], C["N"], 2)
        sq(xo, y, 4, C["N"])
        s.pix(xo + 16, y + 5, l, 13, "t")
    # the wire into engine 0
    wy = (top + bot) / 2
    pts, x, lvl = [], 20, 1
    for wdt in (10, 6, 6, 18, 6, 12, 6, 6, 14):
        pts += [(x, wy - 14 * lvl), (x + wdt, wy - 14 * lvl)]
        x += wdt; lvl ^= 1
    poly(s, pts, "ln")
    s.pix(20, wy + 30, "Wire", 13, "m")
    s.arrow(x + 6, wy, xi - 12, wy)
    # column heads
    for x, head in ((xi, f"{len(W1[0])} in"), (xh, f"{len(W1)} hidden"), (xo, f"{len(W2)} out")):
        s.pix(x, 56, head, 13, "m", "middle")
    # which engine does what: one pixel tag and one word under a bracket
    for x1, x2, tag, word in ((20, 118, "Engine 0", "capture"), (xi - 42, xi + 52, "Engine 1", "features, vote"),
                              (xh - 10, xo + 10, "Engine 2", "network")):
        s.o.append(f'<path d="M{x1} 380v6h{x2 - x1}v-6" fill="none" stroke="{C["R"]}" stroke-width="2" shape-rendering="crispEdges"/>')
        s.pix((x1 + x2) / 2, 406, tag, 13, "nt", "middle")
        s.text((x1 + x2) / 2, 424, word, 13, "m", "middle")
    # legend as pixel swatches
    lx = 16
    for col, word in ((C["N"], "positive"), (C["B"], "negative")):
        sq(lx + 5, 446, 10, col)
        s.pix(lx + 16, 451, word, 12, "m"); lx += 16 + len(word) * 8.2 + 22
    s.pix(lx, 451, "fainter = smaller", 12, "m")
    # results to the side: round 9 (sw/pemu/nn/ROUND9.md, rule pushed before training), grouped 5-fold
    # cross-validation on all real logic-analyser wires; B0 = old recipe and vote, N1 = the shipped network.
    # The first version's sealed FRESH4 test (ROUND8-FRESH4.md) is the last tile.
    nn = os.path.join(HERE, "..", "..", "sw", "pemu", "nn")
    r9 = json.load(open(os.path.join(nn, "round9_result.json")))["candidates"]
    new, old = r9["N1"]["V9"]["la"], r9["B0"]["V8"]["la"]
    ch = json.load(open(os.path.join(nn, "round8_fresh4_result.json")))["chip"]
    px = 624
    for yy in range(48, 456, 8):  # a dotted pixel divider
        sq(px - 18, yy, 3, C["R"])
    s.pix(px, 62, "Cross-checked", 14, "ti")
    s.text(px, 80, f"on {new['n']:,} real wires", 13, "m")
    for k, (big, small) in enumerate(((f"{round(100 * new['overall'])}%", f"named right (was {round(100 * old['overall'])}%)"),
                                      (f"{round(100 * new['awa'])}%", "of its answers right"),
                                      (f"{round(100 * new['neg'])}%", "junk wires refused"),
                                      (f"{ch['correct']}/{ch['answered']}", "first version, sealed test"))):
        y = 128 + k * 78
        s.pix(px, y, big, 30, "ti" if k < 3 else "t")
        s.text(px, y + 22, small, 13, "m")
    s.save("wu-neural-net.svg")

def neural_flow():
    """wu-neural.svg: the recogniser as three engine programs (sw/pemu/nn/firmware.py CHIP: E0 = capture,
    E1 = features and the vote, E2 = the 83-16-7 network; recogniser.json: 128 runs, K = 5 windows, 7 classes)."""
    s = Svg(300, "A neural network on the protocol engines",
            "An unknown wire goes into engine 0, which captures up to 128 pulse widths. Engine 1 turns them into 83 "
            "features, engine 2 runs an integer network with 83 inputs, 16 hidden units and 7 outputs, and engine 1 "
            "votes over 5 windows. The answer is one of six line-code families (NRZ, Manchester, pulse, PWM bit, "
            "one-wire, periodic) or not sure. The engines pass one multiply-add unit between them. It is the same "
            "hardware that runs the protocol programs, loaded with different programs.")
    s.title(16, 30, "A neural network on the protocol engines")
    y, h = 56, 120
    s.box(16, y, 96, h, "g"); s.label(16, y, 96, h, "Wire", ("unknown",))
    xs = (133, 300, 467)
    for x, head, sub in ((xs[0], "Engine 0", ("captures up to", "128 pulse widths")),
                         (xs[1], "Engine 1", ("83 features,", "then a vote", "over 5 windows")),
                         (xs[2], "Engine 2", ("network", "83 → 16 → 7"))):
        s.box(x, y, 146, h, "n"); s.label(x, y, 146, h, head, sub, "nt")
    s.arrow(112, y + h / 2, xs[0], y + h / 2)
    s.arrow(279, y + h / 2, xs[1], y + h / 2)
    s.arrow(446, y + h / 2, xs[2], y + h / 2)
    s.arrow(613, y + h / 2, 634, y + h / 2)
    s.box(634, y, 150, h, "f"); s.label(634, y, 150, h, "Answer", ("NRZ · Manchester", "pulse · PWM bit", "one-wire · periodic", "or not sure"))
    s.box(133, 206, 480, 40, "b"); s.label(133, 206, 480, 40, "Multiply-add unit, handed engine to engine", (), "bt")
    for x in xs:
        s.arrow(x + 73, y + h, x + 73, 206, both=True)
    s.text(16, 280, "Same chip, same engines: a different program load turns the protocol engines into a classifier.", 14, "m")
    s.save("wu-neural.svg")


# ------------------------------------------------------------ nine protocols on real devices
def nine_real(phone=False):
    """wu-nine-real.svg (and the one-column wu-nine-real-phone.svg the site shows below 820 px): the brief's nine
    protocols, each a tile with its peer, a one-line result and one small square per 14 Dec run of record, in order
    (green pass, pink FAIL, orange harness fault; each square also carries a glyph), with a key at the bottom.
    Runs are read from the files bench.html reads (docs/site/bench.py)."""
    from bench import SHORT as short, build, nine_protocols, pixel_mark
    rows, runs, _ = build()
    tiles = nine_protocols(rows)
    assert sum(len(r["runs"]) for t in tiles for r in t["rows"]) == len(runs), "every run of record belongs to one protocol"
    look = {"pass": ("#7FD99A", "\u2713"), "fail": (C["N"], "\u2715"), "fault": (C["T"], "!")}
    real = sum(t["real"] for t in tiles)
    cols, Wd = (1, 360) if phone else (3, 800)
    gap, pad, th, sq = 10, 14, 108, 18
    tw = (Wd - 32 - gap * (cols - 1)) / cols
    nrow = -(-len(tiles) // cols)
    top = 52
    H = int(top + nrow * th + gap * (nrow - 1) + 64)
    desc = (f"{real} of {len(tiles)} protocols in the brief exchanged data with a real device on the Basys 3 FPGA board. "
            + " ".join(f"{t['name']}: peer {t['peer']}. {short.get(t['name'], t['result'])}. 14 Dec runs in order: "
                       + (", ".join(r["kind"].replace("fault", "harness fault").upper() for row in t["rows"] for r in row["runs"]) or "none")
                       + "." for t in tiles))
    s = Svg(H, "The nine protocols on real devices", desc, W=Wd)
    s.title(16, 30, f"{real} of {len(tiles)} protocols met a real device", size=16 if not phone else 13)
    for i, t in enumerate(tiles):
        g, c = divmod(i, cols)
        x, y = 16 + c * (tw + gap), top + g * (th + gap)
        s.box(round(x, 1), y, round(tw, 1), th, "g")
        s.pix(x + pad, y + pad + 14, t["name"], 14, "ti")
        s.text(round(x + pad, 1), y + pad + 34, t["peer"], 12, "m")
        s.text(round(x + pad, 1), y + pad + 52, short.get(t["name"], t["result"]), 12, "t")
        sy = y + th - pad - sq
        k = 0
        for row in t["rows"]:
            for r in row["runs"]:
                colour, glyph = look[r["kind"]]
                bx = x + pad + k * (sq + 5)
                s.o.append(f'<rect x="{bx:.1f}" y="{sy}" width="{sq}" height="{sq}" fill="{colour}"/>')
                s.o.append(f'<g shape-rendering="crispEdges">{pixel_mark(r["kind"], 2, round(bx + 2, 1), sy + 2, C["P"])}</g>')
                k += 1
        if not k:
            s.text(round(x + pad, 1), sy + 11, "10 Dec bench", 11, "m")
    ky = H - 30
    kx = 16
    for kind, word in (("pass", "Pass"), ("fail", "FAIL"), ("fault", "Harness fault")):
        colour, glyph = look[kind]
        s.o.append(f'<rect x="{kx}" y="{ky - 15}" width="{sq}" height="{sq}" fill="{colour}"/>')
        s.o.append(f'<g shape-rendering="crispEdges">{pixel_mark(kind, 2, kx + 2, ky - 13, C["P"])}</g>')
        s.text(kx + sq + 6, ky, word, 12, "m")
        kx += sq + 6 + 9 * len(word) + 22
    if not phone:
        s.text(kx + 10, ky, "One square per 14 Dec matrix start, in order.", 12, "m")
    s.save("wu-nine-real-phone.svg" if phone else "wu-nine-real.svg")

if __name__ == "__main__":
    neural_flow(); neural_net(); blind_flow(); blind_flow_round5(); coverage_round5(); coverage_round5(phone=True); timing_flow(); how_it_runs(); tick_ruler(); proof(); proofs(); ladder(); coverage(); board_reflex(); board_reflex(phone=True); board_bridge(); claim(); claim(dark=True); claim(dark=True, hero=True); ws2812_windows(); nine_real(); nine_real(phone=True)
