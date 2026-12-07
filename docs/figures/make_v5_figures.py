"""Draw the v5 diagrams (block diagram, recogniser pipeline, engine split,
stranger grid, 50 MHz timing) as plain SVG with real text.

    python3 docs/figures/make_v5_figures.py

Style: "Ink & Paper" as in make_figures.py. The SVGs carry their own light
and dark colours (prefers-color-scheme). The accent colour marks what v5
added over v4. Every number below is copied from the repo (sources in the
comments); nothing is measured here.
"""
import os
from xml.sax.saxutils import escape

HERE = os.path.dirname(os.path.abspath(__file__))
FONT = "Archivo, -apple-system, Helvetica, Arial, sans-serif"
NARROW = "'Archivo Narrow', Archivo, sans-serif"

LIGHT = dict(P="#FFFFFF", I="#17191C", R="#CFD5D6", N="#B4315C", NB="#F3DCE4", B="#2F5D8C", BB="#DCE6F0")
DARK = dict(P="#17191C", I="#E8ECEB", R="#4A5258", N="#E56D96", NB="#3E2430", B="#7DB0E3", BB="#22323F")
_RULES = (".bg{fill:%(P)s}.f{fill:%(P)s;stroke:%(I)s}.n{fill:%(NB)s;stroke:%(N)s;stroke-width:2}"
          ".b{fill:%(BB)s;stroke:%(B)s}.t{fill:%(I)s}.nt{fill:%(N)s}.bt{fill:%(B)s}.r{stroke:%(R)s;fill:none}"
          ".ln{stroke:%(I)s;fill:none}.ar{fill:%(I)s}")
CSS = _RULES % LIGHT  # owner (7 Dec): always light, white background, no dark variant


class Svg:
    def __init__(self, w, h, title, desc):
        self.w, self.h, self.o = w, h, []
        self.head = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
                     f'font-family="{FONT}" font-size="13" role="img">'
                     f'<title>{escape(title)}</title><desc>{escape(desc)}</desc>'
                     f'<style>{CSS}</style><defs><marker id="ar" viewBox="0 0 10 10" refX="9" refY="5" '
                     f'markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" class="ar"/></marker></defs>'
                     f'<rect class="bg" width="{w}" height="{h}"/>')

    def box(self, x, y, w, h, cls="f", sw=None):
        s = f' stroke-width="{sw}"' if sw else ""
        self.o.append(f'<rect class="{cls}" x="{x}" y="{y}" width="{w}" height="{h}"{s}/>')

    def text(self, x, y, s, size=12, cls="t", anchor="start", weight=None, narrow=False, rot=None):
        a = f' text-anchor="{anchor}"' if anchor != "start" else ""
        wt = f' font-weight="{weight}"' if weight else ""
        ff = f' font-family="{NARROW}"' if narrow else ""
        tr = f' transform="rotate({rot} {x} {y})"' if rot else ""
        self.o.append(f'<text class="{cls}" x="{x}" y="{y}" font-size="{size}"{a}{wt}{ff}{tr}>{escape(s)}</text>')

    def title(self, x, y, s, cls="t", anchor="start"):
        self.text(x, y, s, 14, cls, anchor, "600", True)

    def arrow(self, x1, y1, x2, y2, both=False, dash=False, cls="ln"):
        m = ' marker-start="url(#ar)"' if both else ""
        d = ' stroke-dasharray="5 3"' if dash else ""
        self.o.append(f'<line class="{cls}" x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}"{d} marker-end="url(#ar)"{m}/>')

    def line(self, x1, y1, x2, y2, cls="ln"):
        self.o.append(f'<line class="{cls}" x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}"/>')

    def save(self, name):
        with open(os.path.join(HERE, name), "w") as f:
            f.write(self.head + "".join(self.o) + "</svg>\n")


def legend(s, x, y):
    s.box(x, y - 10, 14, 12, "n", 1.5)
    s.text(x + 20, y, "new in v5", 11, "nt")
    s.box(x + 100, y - 10, 14, 12, "f")
    s.text(x + 120, y, "already in v4", 11)


# ---------------------------------------------------------------- 1. block
def block_v5():
    s = Svg(900, 560, "PEMU v5 block diagram",
            "A host talks SPI to the chip. Three engines, each with its own 512 by 16 instruction SRAM, "
            "CRC-32 and a line decoder for USB full speed, 10BASE-T and CAN receive, share one 16 by 16 "
            "multiply-accumulate unit and a 1,024 by 16 packet RAM with DMA, and drive the pins.")
    s.box(120, 14, 766, 508, "r"); s.line(120, 14, 120, 14)
    s.text(134, 34, "PEMU v5 chip (Tiny Tapeout, IHP 130 nm, 50 MHz)", 12)
    # host
    s.box(14, 80, 90, 70); s.title(59, 108, "Host", anchor="middle")
    s.text(59, 126, "RP2040 or PC", 11, anchor="middle"); s.text(59, 140, "loads programs", 11, anchor="middle")
    s.arrow(104, 115, 138, 115, both=True); s.text(121, 108, "SPI", 11, anchor="middle")
    # left column
    s.box(138, 60, 140, 110, "n"); s.title(208, 82, "SPI host port", "nt", "middle")
    s.text(208, 100, "registers, FIFOs, step", 11, anchor="middle")
    s.text(208, 116, "host decode registered", 11, anchor="middle"); s.text(208, 130, "(for 50 MHz)", 11, anchor="middle")
    s.text(208, 152, "reads + writes all memories", 10, anchor="middle")
    s.box(138, 200, 140, 120, "n"); s.title(208, 222, "Shared MAC", "nt", "middle")
    s.text(208, 242, "16 x 16 multiply-accumulate", 11, anchor="middle")
    s.text(208, 258, "one owner at a time,", 11, anchor="middle"); s.text(208, 272, "handed on between engines", 11, anchor="middle")
    s.text(208, 292, "fixed latency: constant", 10, anchor="middle"); s.text(208, 304, "timing is kept", 10, anchor="middle")
    s.box(138, 350, 140, 150, "n"); s.title(208, 372, "Packet RAM", "nt", "middle")
    s.text(208, 392, "1,024 x 16 bits", 12, anchor="middle")
    s.text(208, 408, "(v4: 128 x 16)", 11, anchor="middle")
    s.text(208, 428, "one DMA channel", 11, anchor="middle"); s.text(208, 442, "per engine,", 11, anchor="middle")
    s.text(208, 456, "streams a whole frame", 11, anchor="middle"); s.text(208, 470, "at wire speed", 11, anchor="middle")
    # engines frame
    s.box(310, 50, 300, 456, "r"); s.line(310, 50, 310, 50)
    for i, y in enumerate((62, 214, 366)):
        cls = "n" if i == 2 else "f"
        s.box(322, y, 276, 140, cls)
        s.title(334, y + 22, f"Engine {i}" + ("  (third engine)" if i == 2 else ""), "nt" if i == 2 else "t")
        s.box(334, y + 34, 252, 34, "n"); s.text(344, y + 55, "512 x 16 instruction SRAM", 12, "nt")
        s.text(500, y + 55, "(v4: 64 words)", 10)
        s.box(334, y + 76, 120, 24, "n"); s.text(344, y + 92, "CRC-32 unit", 11, "nt")
        s.box(462, y + 76, 124, 24); s.text(472, y + 92, "ticks, FIFOs, X/Y", 11)
        s.text(334, y + 120, "one instruction = 1 + delay ticks", 10)
        s.text(334, y + 133, "any v4 program runs unchanged", 10)
    # left arrows into the engine frame
    s.arrow(278, 115, 310, 115, both=True)
    s.arrow(278, 260, 310, 260, both=True)
    s.arrow(278, 425, 310, 425, both=True)
    # line decoders + pins
    for i, y in enumerate((62, 214, 366)):
        s.box(640, y + 20, 110, 100, "n")
        s.title(695, y + 42, "pe_line", "nt", "middle")
        s.text(695, y + 60, "reads the wire:", 10, anchor="middle")
        s.text(695, y + 74, "USB full speed", 11, anchor="middle")
        s.text(695, y + 88, "10BASE-T", 11, anchor="middle")
        s.text(695, y + 102, "CAN receive", 11, anchor="middle")
        s.arrow(598, y + 70, 640, y + 70, both=True)
        s.arrow(750, y + 70, 782, y + 70, both=True)
    s.box(782, 62, 94, 444); s.title(829, 88, "Pins", anchor="middle")
    for k, t in enumerate(("2-flop input", "synchronisers", "", "differential", "pairs", "(10BASE-T,", "RS-485)", "", "half-clock", "outputs:", "10 ns edge", "placement", "", "open drain", "(I2C)", "", "loopback", "mode")):
        s.text(829, 112 + k * 16, t, 11, anchor="middle")
    s.text(829, 440, "UART SPI I2C CAN", 9, anchor="middle"); s.text(829, 453, "USB Ethernet", 9, anchor="middle")
    s.text(829, 466, "1-Wire DMX SWD ...", 9, anchor="middle"); s.text(829, 482, "all in firmware", 9, anchor="middle")
    s.text(460, 532, "Structure from src/pe_core.v, src/pe_engine.v, src/pe_line.v, src/pe_mac.v and docs/isa.md.", 10)
    legend(s, 14, 545)
    s.save("v5-block-diagram.svg")


# ---------------------------------------------------------- 2. recogniser
def recogniser():
    # numbers: sw/pemu/nn/ROUND6.md (83-16-7, r6_ft), ROUND7.md (L1 vote .444 -> .512,
    # AwA .985 -> .987), VARLEN.md (window up to 128 runs, at least 48)
    s = Svg(900, 540, "How the chip recognises a wire",
            "An unknown wire is cut into a window of up to 128 run lengths, turned into 83 features, "
            "passed through an integer neural network with 83 inputs, 16 hidden neurons and 7 outputs, "
            "and several windows vote. The answer is a class or not sure. About 98 percent right when it "
            "answers; it answers 44.4 percent of messy real wires, 51.2 percent with the vote.")
    xs = (14, 190, 366, 560, 740)
    names = ("1  Unknown wire", "2  Run-length window", "3  83 features", "4  Integer MLP", "5  Vote")
    for x, n in zip(xs, names):
        s.title(x, 30, n, "nt" if x == xs[3] else "t")
    # 1 wire
    s.box(14, 44, 150, 130)
    pts = "24,150 24,100 44,100 44,150 56,150 56,100 62,100 62,150 90,150 90,100 98,100 98,150 138,150 138,100 154,100"
    s.o.append(f'<polyline class="ln" points="{pts}" stroke-width="1.5"/>')
    s.text(89, 76, "any pin, any protocol", 11, anchor="middle"); s.text(89, 92, "no hint what it is", 11, anchor="middle")
    s.text(89, 168, "", 10)
    # 2 window
    s.box(190, 44, 150, 130)
    for k in range(10):
        w = (8, 14, 6, 22, 10, 7, 16, 6, 12, 9)[k]
        s.box(200 + sum((8, 14, 6, 22, 10, 7, 16, 6, 12, 9)[:k]) + k * 2, 100, w, 20, "b")
    s.text(265, 70, "time between edges", 11, anchor="middle")
    s.text(265, 142, "up to 128 runs", 12, anchor="middle")
    s.text(265, 158, "(at least 48; shorter if", 10, anchor="middle"); s.text(265, 170, "the wire goes quiet)", 10, anchor="middle")
    # 3 features
    s.box(366, 44, 164, 130)
    for k in range(20):
        h = (9, 24, 40, 12, 30, 18, 44, 8, 22, 34, 14, 28, 20, 10, 38, 16, 26, 12, 32, 6)[k]
        s.box(378 + k * 7, 140 - h, 5, h, "b")
    s.text(448, 70, "numbers about the runs", 11, anchor="middle")
    s.text(448, 160, "83 numbers", 12, anchor="middle")
    # 4 mlp
    s.box(560, 44, 160, 130, "n")
    cols = ((580, 8), (640, 6), (700, 5))
    layer = []
    for cx, n in cols:
        layer.append([(cx, 70 + j * (88 / (n - 1)) if n > 1 else 110) for j in range(n)])
    for a, b in zip(layer, layer[1:]):
        for p in a:
            for q in b:
                s.o.append(f'<line class="r" x1="{p[0]}" y1="{p[1]:.0f}" x2="{q[0]}" y2="{q[1]:.0f}"/>')
    for lay in layer:
        for (px, py) in lay:
            s.o.append(f'<circle cx="{px}" cy="{py:.0f}" r="4" class="n"/>')
    for (cx, _), t in zip(cols, ("83 in", "16 hidden", "7 out")):
        s.text(cx, 168, t, 10, anchor="middle")
    s.text(640, 62, "(a few of each drawn)", 9, anchor="middle")
    # 5 vote
    s.box(740, 44, 146, 130)
    s.text(813, 68, "up to 5 windows", 11, anchor="middle")
    for k in range(5):
        s.box(756 + k * 26, 78, 20, 20, "b")
        s.text(766 + k * 26, 93, "ABAAC"[k] if False else ("N", "N", "-", "N", "-")[k], 11, "bt", "middle")
    s.text(813, 118, "agree rule (L1):", 11, anchor="middle")
    s.text(813, 134, "2+ windows say one", 10, anchor="middle"); s.text(813, 146, "class, none says", 10, anchor="middle")
    s.text(813, 158, "another, else", 10, anchor="middle"); s.text(813, 170, "\"not sure\"", 10, anchor="middle")
    for a, b in ((164, 190), (340, 366), (530, 560), (720, 740)):
        s.arrow(a, 109, b, 109)
    # classes
    s.text(14, 204, "The answer is one of 7 labels:", 12, weight="600")
    x = 14
    for c in ("NRZ", "MANCH", "PULSE", "PWMBIT", "ONEWIRE", "PERIODIC", "UNKNOWN (\"not sure\")"):
        w = 14 + 8 * len(c)
        s.box(x, 214, w, 26, "n" if c.startswith("UNK") else "f")
        s.text(x + w / 2, 231, c, 11, anchor="middle"); x += w + 8
    # honest numbers
    s.box(14, 262, 872, 218)
    s.title(28, 286, "The honest numbers", "nt")
    s.text(28, 306, "Measured on a selection set of real wires (505 wires, SEL7). The final locked test has not been run yet.", 12)
    rows = (("about 98% right", "when it answers (98.5% for one window, 98.7% with the vote)", "ROUND7.md"),
            ("44.4% answered", "of messy real wires, one window per wire", "ROUND7.md"),
            ("51.2% answered", "with the 5-window agree vote (L1); almost all of the gain is the vote rule", "ROUND7.md"),
            ("82% rejected", "of wires that are none of the 6 protocol families come out \"not sure\" (vote)", "ROUND7.md"))
    for i, (a, b, c) in enumerate(rows):
        y = 336 + i * 30
        s.text(28, y, a, 17, "nt", weight="600", narrow=True); s.text(220, y, b, 12)
        s.text(870, y, c, 10, anchor="end")
    # coverage bars
    s.text(28, 462, "answered:", 11)
    s.box(100, 450, 400, 14, "f"); s.box(100, 450, 400 * 0.444, 14, "b"); s.box(100 + 400 * 0.444, 450, 400 * (0.512 - 0.444), 14, "n")
    s.text(508, 462, "44.4% single window, 51.2% with the vote", 11)
    s.text(14, 505, "Network: 83-16-7, int8 weights, 1,534 bytes, 1,440 multiply-accumulates; about 44,000 clocks (0.9 ms at 50 MHz) per window in chip mode.", 11)
    s.text(14, 522, "Sources: sw/pemu/nn/ROUND6.md, ROUND7.md, VARLEN.md; docs/verification.md. Not re-measured on the layout: this is the model and RTL replay.", 10)
    s.save("v5-recogniser.svg")


# ------------------------------------------------------------- 3. split
def split():
    # sizes: python3 -c "from pemu.nn import firmware as f; [len(f.chip_program(e).code)...]" -> 477 / 494 / 464
    s = Svg(900, 400, "The recogniser split across three engines",
            "The recogniser firmware is three programs, one per engine: engine 0 uses 477 of 512 instruction "
            "words, engine 1 uses 494 and engine 2 uses 464. The shared multiply-accumulate unit is handed "
            "from engine to engine with flags.")
    s.title(14, 28, "Three programs, one MAC, passed along with flags")
    parts = (("Engine 0", 477, "segments a, b1:\ncapture the wire,\nfirst feature pass"),
             ("Engine 1", 494, "segments b2, c1, vote:\nmore feature passes,\nthen the window vote"),
             ("Engine 2", 464, "segments c23, d1:\nfeature passes and\nthe final answer"))
    for i, (n, w, d) in enumerate(parts):
        x = 14 + i * 296
        s.box(x, 50, 270, 200, "f")
        s.title(x + 14, 74, n)
        for k, line in enumerate(d.split("\n")):
            s.text(x + 14, 96 + k * 16, line, 12)
        s.text(x + 14, 168, f"{w} of 512 instruction words", 12, weight="600")
        s.box(x + 14, 180, 240, 18, "f"); s.box(x + 14, 180, 240 * w / 512, 18, "n")
        s.text(x + 14, 218, f"{512 - w} words free", 11)
        s.text(x + 14, 234, f"{w / 512 * 100:.0f}% full", 11)
    s.arrow(284, 120, 310, 120); s.arrow(580, 120, 606, 120)
    s.box(14, 276, 872, 54, "n"); s.title(28, 298, "Shared 16 x 16 MAC", "nt")
    s.text(28, 318, "one engine owns it at a time; hand-over order per window: engine 0, 1, 2, 1, 0 (flags 0 to 3)", 12)
    for i in range(3):
        s.arrow(149 + i * 296, 276, 149 + i * 296, 250, both=True)
    s.text(14, 360, "Word counts are the assembled chip-mode programs (sw/pemu/nn/firmware.py chip_program; verification.md lists 477 / 494 / 464 for the L1 vote).", 10)
    s.text(14, 376, "Each fits the 512-word SRAM. The network weights live in the 1,024-word packet RAM, not in the programs.", 10)
    s.save("v5-recogniser-split.svg")


# ------------------------------------------------------------- 4. stranger
def stranger():
    # stranger/README.md (v4 official grades) and stranger/results/results.json on v5-stranger
    rows = (("swim", "not judged", "not judged"), ("cec", "pass", "pass"), ("aud", "pass", "pass"),
            ("lfast", "pass", "pass"), ("seven_segment", "pass", "pass"),
            ("usb_power_delivery", "pass with host help", "pass, no host help"),
            ("morse", "pass with host help", "all judges PASS"), ("rc_encode", "pass", "pass"),
            ("sda2506", "pass", "pass"), ("microwire", "pass", "pass"))
    s = Svg(900, 460, "Stranger test: ten drawn protocols",
            "Ten protocols were drawn at random with drand. Official v4 run: nine of ten pass every required "
            "judge including the real sigrok-cli (USB Power Delivery and morse with host help); swim was not "
            "judged because of a harness bug. Separate v5 run of the same ten: nine of ten pass, USB Power "
            "Delivery fully, using the CRC-32 unit; swim again not judged.")
    s.title(14, 26, "Ten protocols drawn at random (drand round 34613812), given to fresh AI agents with only the manual")
    s.title(200, 54, "Official run on v4", "t"); s.title(520, 54, "Separate run on v5", "nt")
    for i, (p, a, b) in enumerate(rows):
        y = 66 + i * 32
        s.text(14, y + 20, p, 12)
        for x, g in ((200, a), (520, b)):
            cls = "f" if g == "not judged" else ("b" if "host help" in g else ("n" if x == 520 else "b"))
            if x == 520 and "no host" in g:
                cls = "n"
            s.box(x, y, 300, 26, cls if x == 200 else ("f" if g == "not judged" else "n"))
            s.text(x + 12, y + 18, g, 12)
    s.text(14, 408, "v4 official: 9 of 10 pass every required judge, real sigrok-cli included (run 47821435900); host help = the host computed the CRC-32 or the lookup table.", 11)
    s.text(14, 424, "v5 run: 9 of 10 (run 47823815239); USB PD is one 142-instruction program, no host help. swim: the judge's decoder crashes (a harness bug), so it is not judged.", 11)
    s.text(14, 444, "The official result is the v4 run. The v5 run is separately labelled and does not replace it. Source: stranger/README.md, stranger/V5RUN.md.", 10)
    s.save("v5-stranger-grid.svg")


# ------------------------------------------------------------- 5. timing
def timing():
    # docs/v5-layout-notes.md, "v5-speed" section: slow-corner setup slack after routing
    s = Svg(900, 496, "Closing 50 MHz at the slow corner",
            "Slow-corner setup slack after routing: minus 7.50 nanoseconds at the start, minus 6.78 after the "
            "registered host decode and parallel line decoder, plus 2.13 nanoseconds after the early "
            "differential-pin decision, SRAM pin buffers and slow-corner repair.")
    s.title(14, 26, "Slow-corner setup slack after routing (ns); above zero meets 50 MHz")
    x0, ybase, sc = 90, 190, 14.0  # zero line at y=190; 14 px per ns
    s.line(60, ybase, 860, ybase)
    s.text(54, ybase + 4, "0", 11, anchor="end")
    vals = (("Start (merged v5)", -7.50, "f"), ("Registered host decode\n+ line decoder in parallel", -6.78, "f"), ("+ early pin decision, SRAM pin\nbuffers, slow-corner repair", 2.13, "n"))
    for i, (lab, v, cls) in enumerate(vals):
        x = 130 + i * 260
        h = abs(v) * sc
        y = ybase if v < 0 else ybase - h
        s.box(x, y, 120, h, cls, 2 if cls == "n" else None)
        s.text(x + 60, (y + h + 18) if v < 0 else (y - 8), f"{v:+.2f} ns".replace("-", "−"), 15, "nt" if cls == "n" else "t", "middle", "600", True)
        for k, l in enumerate(lab.split("\n")):
            s.text(x + 60, 340 + k * 14, l, 11, anchor="middle")
    s.text(14, 384, "The four fixes", 13, weight="600")
    for k, t in enumerate(("1  Host bus decode is registered, so no write enable waits for an address compare.",
                           "2  The line decoder (pe_line) computes both sample candidates in parallel; the pin edge only picks one.",
                           "3  The differential-pair rule is decided early from the decoded instruction, not from the finished 16-bit masks.",
                           "4  Buffers on every SRAM pin plus repair at the slow corner (slew limit 0.75 ns, fan-out 8, timing-driven placement).")):
        s.text(14, 406 + k * 18, t, 12)
    s.text(14, 482, "Steps 1-2 measured as -6.78 ns (RTL only, old flow); 3-4 give +2.13 ns (layout A, home run 47685253497). Source: docs/v5-layout-notes.md, v5-speed.", 10)
    s.save("v5-timing.svg")


if __name__ == "__main__":
    block_v5(); recogniser(); split(); stranger(); timing()
