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
def stranger():
    # stranger/README.md (v4 official grades) and stranger/V5RUN.md (v5-stranger branch)
    rows = (("swim", "not judged", "not judged"), ("cec", "pass", "pass"), ("aud", "pass", "pass"),
            ("lfast", "pass", "pass"), ("seven_segment", "pass", "pass"),
            ("usb_power_delivery", "pass, host help", "pass, CRC-32 on chip"),
            ("morse", "pass, host help", "all judges pass"), ("rc_encode", "pass", "pass"),
            ("sda2506", "pass", "pass"), ("microwire", "pass", "pass"))
    s = Svg(470, "Stranger test: ten drawn protocols",
            "Ten protocols were drawn at random. Official pre-registered run, written against the previous "
            "revision's manual: nine of ten pass every required judge including the real sigrok-cli (USB Power "
            "Delivery and morse with host help); swim was not judged because of a harness bug. Run on v5 "
            "of the same ten: nine of ten pass, USB Power Delivery with its CRC-32 on the chip; swim again "
            "not judged.")
    s.title(16, 30, "Stranger test: 10 protocols drawn at random", size=18)
    s.title(220, 66, "Official pre-registered run"); s.title(510, 66, "Run on v5", "nt")
    for i, (p, a, b) in enumerate(rows):
        y = 78 + i * 32
        s.text(16, y + 19, p, 14)
        for x, g in ((210, a), (500, b)):
            cls = "g" if g == "not judged" else ("f" if "host help" in g and "no host" not in g else "b")
            if x == 500 and g != a:
                cls = "n"
            s.box(x, y, 274, 26, cls, 4)
            s.text(x + 12, y + 18, g, 14, "m" if g == "not judged" else "t")
    s.line(16, 408, 784, 408, "fr")
    s.title(16, 434, "Result"); s.title(222, 434, "9 of 10"); s.title(512, 434, "9 of 10", "nt")
    s.text(16, 460, "The official run used the previous revision's manual; the v5 run does not replace it.", 14, "m")
    s.save("v5-stranger-grid.svg")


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


if __name__ == "__main__":
    block_v5(); recogniser(); split(); stranger(); timing(); band()
