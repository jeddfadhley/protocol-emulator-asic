"""Draw the v5 diagrams (block diagram, recogniser pipeline, engine split,
stranger grid, 50 MHz timing) as plain SVG with real text.

    python3 docs/figures/make_v5_figures.py

Owner rules (7 Dec): white background, light colours only, no dark variant.
Sized for the site's ~800 px content column: viewBox 800 wide, body text at
least 14 px, titles at least 16 px. A few words per box; details live in the
captions in the markdown pages. The figures describe the chip as it is:
pink is only an accent (the engine), blue marks what the engines share. Every number is copied from the repo (sources in the comments);
nothing is measured here.
"""
import os
from xml.sax.saxutils import escape

HERE = os.path.dirname(os.path.abspath(__file__))
FONT = "Archivo, -apple-system, Helvetica, Arial, sans-serif"
W = 800

C = dict(P="#FFFFFF", I="#17191C", M="#5A6168", R="#C9CFD2", G="#F1F3F4",
         N="#B4315C", NB="#F3DCE4", B="#2F5D8C", BB="#DCE6F0")
CSS = (".f{fill:%(P)s;stroke:%(I)s;stroke-width:1.5}.n{fill:%(NB)s;stroke:%(N)s;stroke-width:2}"
       ".b{fill:%(BB)s;stroke:%(B)s;stroke-width:1.5}.g{fill:%(G)s;stroke:%(R)s;stroke-width:1.5}"
       ".k{fill:%(I)s}.fr{fill:none;stroke:%(R)s;stroke-width:1.5}"
       ".t{fill:%(I)s}.m{fill:%(M)s}.nt{fill:%(N)s}.bt{fill:%(B)s}.w{fill:#FFFFFF}"
       ".ln{stroke:%(I)s;stroke-width:1.5;fill:none}.ar{fill:%(I)s}") % C


class Svg:
    def __init__(self, h, title, desc):
        self.h, self.o = h, []
        self.head = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {h}" width="{W}" height="{h}" '
                     f'font-family="{FONT}" font-size="14" role="img">'
                     f'<title>{escape(title)}</title><desc>{escape(desc)}</desc>'
                     f'<style>{CSS}</style><defs><marker id="ar" viewBox="0 0 10 10" refX="9" refY="5" '
                     f'markerWidth="8" markerHeight="8" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" class="ar"/></marker></defs>'
                     f'<rect fill="#FFFFFF" width="{W}" height="{h}"/>')

    def box(self, x, y, w, h, cls="f", r=6):
        self.o.append(f'<rect class="{cls}" x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}"/>')

    def text(self, x, y, s, size=14, cls="t", anchor="start", bold=False):
        a = f' text-anchor="{anchor}"' if anchor != "start" else ""
        wt = ' font-weight="700"' if bold else ""
        self.o.append(f'<text class="{cls}" x="{x}" y="{y}" font-size="{size}"{a}{wt}>{escape(s)}</text>')

    def title(self, x, y, s, cls="t", anchor="start", size=16):
        self.text(x, y, s, size, cls, anchor, True)

    def label(self, x, y, w, h, head, sub=(), cls="t"):
        """Centred bold head plus up to two short lines."""
        lines = [head] + list(sub)
        top = y + h / 2 - (len(lines) - 1) * 10 + 5
        for k, l in enumerate(lines):
            if k == 0:
                self.title(x + w / 2, top, l, cls, "middle")
            else:
                self.text(x + w / 2, top + k * 20, l, 14, "t", "middle")

    def arrow(self, x1, y1, x2, y2, both=False):
        m = ' marker-start="url(#ar)"' if both else ""
        self.o.append(f'<line class="ln" x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" marker-end="url(#ar)"{m}/>')

    def line(self, x1, y1, x2, y2, cls="ln", dash=None):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.o.append(f'<line class="{cls}" x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}"{d}/>')

    def save(self, name):
        with open(os.path.join(HERE, name), "w") as f:
            f.write(self.head + "".join(self.o) + "</svg>\n")


# ---------------------------------------------------------------- 1. block
def block_v5():
    # structure: src/pe_core.v, src/pe_engine.v, src/pe_line.v, src/pe_mac.v, docs/isa.md
    s = Svg(388, "PEMU v5 block diagram",
            "A host talks SPI to the chip's host port. The chip has three identical engine slices; each has an "
            "engine, a 512 by 16 instruction SRAM, a CRC-32 unit and a pe_line line decoder, and drives the pins. "
            "All three share one 16 by 16 multiply-accumulate unit and a 1,024 by 16 packet RAM with DMA.")
    s.title(124, 30, "PEMU v5 chip  ·  IHP 130 nm  ·  50 MHz")
    s.box(124, 44, 672, 328, "fr", 10)
    # host + port
    s.box(12, 108, 96, 100); s.label(12, 108, 96, 100, "Host", ("PC or", "RP2040"))
    s.arrow(108, 158, 140, 158, both=True); s.text(124, 150, "SPI", 14, "t", "middle", True)
    s.box(140, 108, 110, 100); s.label(140, 108, 110, 100, "SPI", ("host port",))
    s.arrow(250, 158, 282, 158, both=True)
    # one engine slice, drawn once, with x3 badge and stacked shadows
    for d in (16, 8):
        s.box(282 + d, 78 - d, 410, 160, "f", 10)
    s.box(282, 78, 410, 160, "f", 10)
    s.title(296, 102, "Engine slice")
    s.box(620, 86, 58, 26, "k", 13); s.text(649, 105, "× 3", 16, "w", "middle", True)
    s.box(296, 118, 100, 106, "n"); s.label(296, 118, 100, 106, "Engine", ("runs the", "program"), "nt")
    s.box(410, 118, 140, 46); s.label(410, 116, 140, 46, "Program SRAM", ("512 × 16",))
    s.box(410, 178, 140, 46); s.label(410, 178, 140, 46, "CRC-32", ())
    s.box(564, 118, 114, 106); s.label(564, 118, 114, 106, "Line decoder", ("reads the", "wire"))
    s.arrow(396, 141, 410, 141); s.arrow(396, 201, 410, 201); s.arrow(550, 171, 564, 171)
    # pins
    s.arrow(692, 158, 722, 158, both=True)
    s.box(722, 78, 64, 160); s.label(722, 78, 64, 160, "Pins")
    # shared units
    s.box(282, 290, 190, 64, "b"); s.label(282, 290, 190, 64, "Shared MAC", ("16 × 16 multiply-add",), "bt")
    s.box(502, 290, 190, 64, "b"); s.label(502, 290, 190, 64, "Packet RAM", ("1,024 × 16 + DMA",), "bt")
    s.arrow(377, 238, 377, 290, both=True); s.arrow(597, 238, 597, 290, both=True)
    s.text(487, 270, "shared by all 3", 14, "m", "middle")
    s.save("v5-block-diagram.svg")


# ---------------------------------------------------------- 2. recogniser
def recogniser():
    # numbers: sw/pemu/nn/ROUND6.md (83-16-7), ROUND7.md (L1 vote .444 -> .512,
    # right when answering ~98%), VARLEN.md (window up to 128 runs)
    s = Svg(410, "How the chip recognises a wire",
            "Five steps, left to right: an unknown wire; a window of up to 128 run lengths; 83 features; "
            "a tiny integer network with 83 inputs, 16 hidden and 7 outputs; a vote over up to 5 windows. "
            "The answer is a class or not sure. About 98 percent right when it answers; it answers 44.4 percent "
            "of messy real wires, 51.2 percent with the vote. Measured on a selection set; the final locked "
            "test has not been run yet.")
    s.title(16, 30, "How the chip recognises a wire", size=18)
    steps = (("Wire", ("unknown",)), ("Window", ("≤ 128 runs",)), ("Features", ("83 numbers",)),
             ("Network", ("83 · 16 · 7",)), ("Vote", ("up to 5", "windows")))
    for i, (h, sub) in enumerate(steps):
        x = 16 + i * 156
        s.box(x, 52, 128, 92); s.label(x, 52, 128, 92, h, sub)
        if i:
            s.arrow(x - 28, 98, x, 98)
    s.arrow(720, 144, 720, 172)
    s.box(436, 172, 352, 46, "b"); s.label(436, 172, 352, 46, "Answer: a class, or “not sure”", (), "bt")
    tiles = (("about 98%", "right when it answers"), ("44.4%", "of messy wires answered"),
             ("51.2%", "answered with the vote"))
    for i, (big, lab) in enumerate(tiles):
        x = 16 + i * 260
        s.box(x, 250, 248, 96, "g")
        s.text(x + 124, 292, big, 30, "bt", "middle", True)
        s.text(x + 124, 324, lab, 14, "t", "middle")
    s.text(16, 384, "Measured on a selection set. The final locked test has not been run yet.", 14, "m")
    s.save("v5-recogniser.svg")


# ------------------------------------------------------------- 3. split
def split():
    # sizes: pemu.nn.firmware chip_program -> 477 / 494 / 464 (docs/verification.md, L1 vote)
    s = Svg(300, "The recogniser split across three engines",
            "The recogniser firmware is three programs, one per engine: engine 0 uses 477 of 512 instruction "
            "words, engine 1 uses 494 and engine 2 uses 464. The shared multiply-accumulate unit is passed "
            "from engine to engine with flags.")
    s.title(20, 30, "Recogniser: three programs, one shared MAC", size=18)
    for i, w in enumerate((477, 494, 464)):
        x = 20 + i * 260
        s.box(x, 50, 240, 130)
        s.title(x + 120, 80, f"Engine {i}", anchor="middle")
        s.text(x + 120, 112, f"{w} of 512 words", 16, "t", "middle")
        s.box(x + 20, 130, 200, 22, "g", 4); s.box(x + 20, 130, 200 * w / 512, 22, "b", 4)
        if i:
            s.arrow(x - 20, 115, x, 115)
    s.box(20, 222, 760, 56, "n"); s.label(20, 222, 760, 56, "Shared MAC, passed along with flags", (), "nt")
    for i in range(3):
        s.arrow(140 + i * 260, 180, 140 + i * 260, 222, both=True)
    s.save("v5-recogniser-split.svg")


# ------------------------------------------------------------- 4. stranger
# Real sigrok-cli verdict for test 2: None while the sigrok.yaml run is in
# progress, else the run id (all ten PASS on every required judge).
SIGROK2 = 47897966685


def stranger():
    # stranger/README.md "Results of test 2", stranger/results2/results.md,
    # stranger/<p>/NOTES.md (instruction counts, host help); decoder names from
    # each sigrok decoder's longname/desc.
    rows = (("sle44xx", "smart-card memory (SLE 44xx)", "9"),
            ("em4305", "125 kHz RFID tag (EM4305)", "18 + 62"),
            ("ir_sirc", "Sony infrared remote", "15"),
            ("ir_rc6", "RC-6 infrared remote", "22"),
            ("tdm_audio", "multi-channel audio (TDM)", "5"),
            ("t55xx", "125 kHz RFID tag (T55xx)", "26"),
            ("maple_bus", "Sega Dreamcast controller bus", "42"),
            ("xy2-100", "laser scanner mirrors", "12"),
            ("flexray", "car network, 10 Mbit/s, 2 CRCs", "80 + 14"),
            ("dsi", "lighting control (DSI)", "11"))
    real = "PASS" if SIGROK2 else "running"
    s = Svg(512, "Stranger test 2: ten protocols drawn at random",
            "Ten protocols drawn by a public random beacon on 7 December 2026, each written for PEMU v5 by a "
            "fresh AI agent from the manual alone. All ten pass our stand-in judge with no host help; "
            + ("all ten also pass the real, unmodified sigrok-cli." if SIGROK2 else
               "the real sigrok-cli confirmation was still running when this figure was drawn."))
    s.title(16, 30, "Stranger test 2: 10 protocols drawn at random, 7 Dec 2026", size=18)
    s.text(16, 52, "Each written for PEMU v5 by a fresh AI agent from the manual alone, one session each.", 14, "m")
    for x, h in ((16, "Protocol"), (346, "Instructions"), (470, "Our judge"), (582, "Real sigrok-cli"),
                 (710, "Grade")):
        s.title(x, 84, h, size=14)
    for i, (p, d, n) in enumerate(rows):
        y = 94 + i * 34
        s.text(16, y + 19, p, 14, bold=True)
        s.text(110, y + 19, d, 14, "m")
        s.text(346, y + 19, n, 14)
        s.box(470, y + 2, 98, 26, "b", 4); s.text(482, y + 20, "PASS", 14, "bt", bold=True)
        s.box(582, y + 2, 116, 26, "b" if SIGROK2 else "g", 4)
        s.text(594, y + 20, real, 14, "bt" if SIGROK2 else "m", bold=bool(SIGROK2))
        s.box(710, y + 2, 74, 26, "b" if SIGROK2 else "g", 4)
        s.text(722, y + 20, "pass" if SIGROK2 else "pending", 14, "bt" if SIGROK2 else "m")
    s.line(16, 440, 784, 440, "fr")
    s.title(16, 466, ("Result: 10 of 10 pass every judge, no host help (on the reference model)" if SIGROK2 else
                      "10 of 10 on our judge, with no host help; sigrok-cli confirmation running"), size=16)
    s.text(16, 492, "Host help = the host computes something the protocol needs. Here it only loads programs "
           "and feeds data.", 14, "m")
    s.save("v5-stranger-grid.svg")


# ------------------------------------------------- 6. how the evidence is made
def flows():
    # stranger/README.md (rules, test 2), docs/programming.md, docs/verification.md
    def chain(s, y, steps, w, gap, accent=None):
        x = 16
        for k, (head, sub) in enumerate(steps):
            s.box(x, y, w, 74, "n" if k == accent else "f", 6)
            s.label(x, y, w, 74, head, sub)
            if k < len(steps) - 1:
                s.arrow(x + w + 2, y + 37, x + w + gap - 2, y + 37)
            x += w + gap

    s = Svg(150, "How a protocol becomes a PEMU program",
            "A protocol's rules become a short assembly program, the assembler turns it into 16-bit "
            "instruction words, the host loads them into an engine over SPI, and the engine drives the "
            "pins on exact clock ticks.")
    s.title(16, 30, "How a protocol becomes a program")
    chain(s, 52, (("Protocol rules", ("bits, timing,", "checksums")),
                  ("Program", ("2 to 64 lines of", "PEMU assembly")),
                  ("Assembler", ("16-bit words,", "timing exact")),
                  ("Host loads it", ("over SPI into", "an engine")),
                  ("Engine drives pins", ("every edge on", "its clock tick"))), 140, 17, 4)
    s.save("v5-protocol-flow.svg")

    s = Svg(150, "How the stranger test works",
            "Rules committed first; a public random beacon picks ten protocols; ten fresh AI agents each "
            "write one program from the manual alone; two judges, our stand-in and the real sigrok-cli, "
            "decode the pin trace; everything is published, failures included.")
    s.title(16, 30, "How the stranger test works")
    chain(s, 52, (("Rules first", ("committed before", "the draw")),
                  ("Public beacon", ("drand picks 10", "of sigrok's list")),
                  ("Fresh AI agents", ("one session each,", "manual only")),
                  ("Two judges", ("our stand-in and", "real sigrok-cli")),
                  ("All published", ("grades, transcripts,", "failures too"))), 140, 17)
    s.save("v5-stranger-flow.svg")


# ------------------------------------------------- 7. verification layers
def layers():
    # docs/verification.md, docs/writeup.md "Design and verification"
    s = Svg(330, "Three kinds of verification",
            "Formal methods prove properties for every input: the pad-level timing proof, engine, FIFO and "
            "DMA proofs, program proofs. Constrained random testing compares the RTL with a separate Python "
            "model on every clock, with coverage gates and random memory start-up. AI-assisted "
            "verification: tests written by another company's AI, the stranger test judged by sigrok, and "
            "sceptical reviewer agents. All rest on the layout checks: Tiny Tapeout's flow, precheck and gate-level test.")
    s.title(16, 30, "Three kinds of verification, one chip")
    cols = (("Formal methods", "proof for every input",
             ("Timing proof at the pads", "Engine, FIFO, DMA proofs", "Programs vs their specs")),
            ("Constrained random", "RTL vs model, every clock",
             ("Lockstep co-simulation", "Coverage gates", "Random memory start-up")),
            ("AI-assisted", "AI checking AI's work",
             ("Outside AI's tests", "Stranger test + sigrok", "Sceptical reviewer agents")))
    for k, (head, sub, items) in enumerate(cols):
        x = 16 + k * 260
        s.box(x, 48, 248, 200, "f", 6)
        s.title(x + 124, 76, head, anchor="middle")
        s.text(x + 124, 98, sub, 14, "m", "middle")
        for j, it in enumerate(items):
            s.box(x + 14, 112 + j * 44, 220, 34, "b", 4)
            s.text(x + 124, 134 + j * 44, it, 14, "t", "middle")
    s.box(16, 262, 768, 52, "g", 6)
    s.label(16, 262, 768, 52, "Layout: Tiny Tapeout GDS flow, precheck, gate-level test, 50 MHz slow corner")
    s.save("v5-verification-layers.svg")


# ------------------------------------------------------------- 5. timing
def timing():
    # docs/v5-layout-notes.md, "v5-speed": slow-corner setup slack after routing
    s = Svg(470, "Closing 50 MHz at the slow corner",
            "Slow-corner setup slack after routing: minus 7.50 nanoseconds at the start, minus 6.78 after fixes "
            "1 and 2 (registered host decode, parallel line decoder), plus 2.13 nanoseconds after fixes 3 and 4 "
            "(early differential-pin decision, SRAM pin buffers and slow-corner repair). Above zero meets 50 MHz.")
    s.title(16, 30, "Slow-corner timing slack (ns)", size=18)
    z, sc = 120, 14.0
    s.line(80, z, 784, z)
    s.text(72, z + 5, "0", 14, "t", "end")
    s.text(90, z - 46, "meets 50 MHz ↑", 14, "m"); s.text(90, z + 30, "fails ↓", 14, "m")
    vals = (("Start", -7.50, "f"), ("+ fixes 1–2", -6.78, "f"), ("+ fixes 3–4", 2.13, "n"))
    for i, (lab, v, cls) in enumerate(vals):
        x = 220 + i * 190
        h = abs(v) * sc
        y = z if v < 0 else z - h
        s.box(x, y, 120, h, cls, 3)
        ty = (y + h + 24) if v < 0 else (y - 10)
        s.text(x + 60, ty, f"{v:+.2f}".replace("-", "−"), 20, "nt" if cls == "n" else "t", "middle", True)
        s.text(x + 60, 290, lab, 16, "t", "middle", True)
    s.line(16, 314, 784, 314, "fr")
    s.title(16, 342, "The four fixes")
    for k, t in enumerate(("1  Registered host decode", "2  Parallel line decoder",
                           "3  Early pin decision", "4  SRAM pin buffers + repair")):
        s.text(16 + (k % 2) * 392, 374 + (k // 2) * 28, t, 15)
    s.text(16, 450, "Above zero meets 50 MHz at the slow corner, after routing.", 14, "m")
    s.save("v5-timing.svg")


# ---------------------------------------------------------------- 6. band
def band():
    # roles: sw/pemu/band.py, sw/programs/edges.pasm, drums.pasm; pins and resistors as in docs/band.md
    s = Svg(300, "The PEMU band: what each engine plays",
            "Engine 0 plays the chord, up to four notes at once, on pins 0 to 3. Engine 1 plays the melody, the "
            "bass and a counter-melody on pins 4 to 7. For both, the host computes every note edge and the chip times them. Engine 2 "
            "makes the drums itself, a kick on pin 8 and snare and hat noise on pin 9. Each pin has its own "
            "resistor, chosen for the balance, into one speaker input.")
    s.title(16, 30, "The PEMU band: three engines, ten pins, one speaker", size=18)
    cols = (("Engine 0", "chord", "up to 4 notes at once", "pins 0-3, 20k"),
            ("Engine 1", "melody, bass,", "counter-melody", "pins 4-7, 6.8k-12k"),
            ("Engine 2", "drums", "made on the chip", "pins 8-9, 4.7k/3.9k"))
    for i, (e, role, sub, pins) in enumerate(cols):
        x = 16 + i * 200
        s.box(x, 52, 184, 110, "n" if i == 2 else "f")
        s.label(x, 52, 184, 110, e, (role, sub), "nt" if i == 2 else "t")
        s.arrow(x + 92, 162, x + 92, 196)
        s.text(x + 100, 186, pins, 13, "m", "start")
    s.box(16, 200, 584, 36, "g"); s.label(16, 200, 584, 36, "resistors, one per pin, joined; 33 nF to ground")
    s.arrow(308, 236, 308, 262)
    s.box(228, 262, 160, 28, "b"); s.label(228, 262, 160, 28, "speaker or amplifier", (), "bt")
    s.box(630, 52, 154, 110, "g")
    s.text(707, 80, "Engines 0 and 1:", 14, "t", "middle", True)
    s.text(707, 104, "the host computes", 14, "t", "middle")
    s.text(707, 124, "every note edge;", 14, "t", "middle")
    s.text(707, 144, "the chip times them", 14, "t", "middle")
    s.box(630, 200, 154, 90, "g")
    s.text(707, 226, "Never an arpeggio:", 14, "t", "middle", True)
    s.text(707, 250, "every note has", 14, "t", "middle")
    s.text(707, 270, "its own pin", 14, "t", "middle")
    s.save("v5-band.svg")


# ------------------------------------------------------------- 8. area
def area():
    # die 1,724 x 711 um (docs/writeup.md, layout render caption); macro sizes from
    # macro/RM_IHPSG13_1P_512x16_c2_bm_bist (236.8 x 191.34 um) and _1024x16_ (236.8 x 336.46 um) LEFs
    die = 1724 * 711
    imem, pram = 236.8 * 191.34, 236.8 * 336.46
    parts = (("3 instruction memories (SRAM, 512 x 16 each)", 3 * imem, "n"),
             ("Packet RAM (SRAM, 1,024 x 16)", pram, "b"),
             ("Logic and wiring: engines, CRC, MAC, line decoders, host port, FIFOs", die - 3 * imem - pram, "g"))
    s = Svg(250, "What fills the tile",
            "The 1,724 by 711 micrometre tile: the three instruction SRAMs take about 11 percent, the packet RAM "
            "about 6.5 percent, and the logic, wiring and power straps the remaining 82 percent.")
    s.title(16, 30, "What fills the tile (1,724 × 711 µm, 1.23 mm²)")
    x = 16
    for name, a, cls in parts:
        w = 768 * a / die
        s.box(x, 50, w, 56, cls, 0)
        s.text(x + w / 2, 84, f"{100 * a / die:.1f}%", 15, "t", "middle", True)
        x += w
    for k, (name, a, cls) in enumerate(parts):
        y = 134 + k * 30
        s.box(16, y - 15, 20, 20, cls, 2)
        s.text(46, y, f"{name}: {a / 1e6:.3f} mm²", 14)
    s.text(16, 236, "Memory sizes from the IHP SRAM macros' layout files; the rest is everything else in the tile.", 14, "m")
    s.save("v5-area.svg")


# ------------------------------------------------- 9. reference-page glance figures
def encoding():
    # docs/isa.md section 3 (16-bit word, opcode table)
    s = Svg(250, "PEMU instruction encoding",
            "Every instruction is 16 bits: a 3-bit opcode, 5 bits of side-set value and delay, and 8 bits of "
            "operands. Eight opcodes: JMP (two encodings), WAIT, IN, OUT, PUSH or PULL, MOV, SET. Each "
            "instruction takes 1 + delay ticks.")
    s.title(16, 30, "One instruction = 16 bits, and exactly 1 + delay ticks")
    fields = ((15, 13, "opcode", "n"), (12, 8, "side-set / delay", "b"), (7, 0, "operands", "f"))
    cw = 768 / 16
    for hi, lo, name, cls in fields:
        x = 16 + (15 - hi) * cw; w = (hi - lo + 1) * cw
        s.box(x, 60, w, 46, cls, 0)
        s.title(x + w / 2, 89, name, anchor="middle", size=15)
        s.text(x + 6, 54, str(hi), 12, "m"); s.text(x + w - 6, 54, str(lo), 12, "m", "end")
    ops = ("000 JMP", "001 WAIT", "010 IN", "011 OUT", "100 PUSH/PULL", "101 MOV", "110 JMP (words 32-63)", "111 SET")
    for k, o in enumerate(ops):
        x = 16 + (k % 4) * 192; y = 128 + (k // 4) * 40
        s.box(x, y, 184, 32, "g", 4); s.text(x + 10, y + 21, o, 14)
    s.text(16, 232, "The top bits of the side/delay field set pins for free; the rest is the delay (0-31 ticks).", 14, "m")
    s.save("v5-encoding.svg")


def pinout():
    # info.yaml pinout
    import re
    pins = dict(re.findall(r'^\s*(u\w+\[\d\]):\s*"([^"]*)"', open(os.path.join(HERE, "..", "..", "info.yaml")).read(), re.M))
    s = Svg(420, "PEMU pinout",
            "Inputs ui 0 to 7: five engine inputs and the host SPI CS, SCK and MOSI. Outputs uo 0 to 7: seven "
            "engine outputs and the host SPI MISO. Bidirectional uio 0 to 7: eight engine pins.")
    s.title(16, 30, "Pinout (Tiny Tapeout 24 signal pins)")
    s.box(300, 50, 200, 340, "n", 6); s.title(400, 210, "PEMU", "nt", "middle", 20)
    s.text(400, 234, "3 engines", 14, "t", "middle")
    def short(v):
        return v.split(" (")[0]
    for k in range(8):
        y = 72 + k * 40
        a, b = f"ui[{k}]", f"uo[{k}]"
        host = pins[a].startswith("HOST")
        s.box(16, y - 16, 270, 28, "b" if host else "f", 4)
        s.text(26, y + 3, f"{a}  {short(pins[a])}", 14, "bt" if host else "t")
        s.arrow(288, y - 2, 298, y - 2)
        host = pins[b].startswith("HOST")
        s.box(514, y - 16, 270, 28, "b" if host else "f", 4)
        s.text(524, y + 3, f"{b}  {short(pins[b])}", 14, "bt" if host else "t")
        s.arrow(502, y - 2, 512, y - 2)
    s.text(400, 270, "uio[0-7]: GPIO0-7,", 14, "t", "middle")
    s.text(400, 290, "8 bidirectional", 14, "t", "middle")
    s.text(400, 310, "engine pins", 14, "t", "middle")
    s.text(16, 410, "Blue: the host's SPI port. Everything else belongs to the engines' programs.", 14, "m")
    s.save("v5-pinout.svg")


def glance_flows():
    def chain(s, steps, accent=None):
        x = 16
        for k, (head, sub) in enumerate(steps):
            s.box(x, 52, 140, 74, "n" if k == accent else "f", 6)
            s.label(x, 52, 140, 74, head, sub)
            if k < len(steps) - 1:
                s.arrow(x + 142, 89, x + 155, 89)
            x += 157
    # docs/ai-usage.md "Who did what"
    s = Svg(150, "Who did what", "The owner decides; Claude writes the code, proofs and documents; tests and "
            "proofs check it; separate reviewer agents attack the claims; results are published with run IDs.")
    s.title(16, 30, "Who did what")
    chain(s, (("Owner", ("decides, runs", "the hardware")), ("Claude", ("writes RTL, firmware,", "tests, docs")),
              ("Checks", ("tests, proofs,", "outside judges")), ("Reviewer agents", ("attack the", "claims")),
              ("Published", ("with CI", "run IDs"))))
    s.save("v5-who-did-what.svg")
    # docs/fpga.md sections 4-6
    s = Svg(150, "Run PEMU on an FPGA in three steps", "Get the bitstream from CI, load it onto the board, "
            "then talk to PEMU from Python over the USB serial link.")
    s.title(16, 30, "On an FPGA board: three steps")
    chain(s, (("Computer", ("Python 3,", "USB cable")), ("1. Get", ("the bitstream", "(CI builds it)")),
              ("2. Load", ("it onto", "the board")), ("3. Talk", ("python3 -m", "pemu.fpga")),
              ("PEMU pins", ("on the board's", "headers"))), accent=4)
    s.save("v5-fpga-steps.svg")


if __name__ == "__main__":
    block_v5(); recogniser(); split(); stranger(); timing(); band(); flows(); layers(); area(); encoding(); pinout(); glance_flows()
