"""Static diagrams for the write-up, as plain SVG that renders on GitHub.

    python3 tools/figs/diagrams.py

Writes, in docs/figures/:
  engine-datapath.svg       one engine's fetch loop and datapath
  verification-flow.svg     how model, RTL, formal, gate level, board, sigrok
                            and the stranger test relate
  pad-late-write-fix.svg    the late-write pad glitch, before and after the fix
  stranger-protocol.svg     the stranger test, from pre-registration to verdict

Sources for every label are given next to each function. The timing
diagram is made from a model run by uart_timing.py instead.
"""
from svgkit import ACCENT, ACCENT_FILL, FILL, GREY, INK, RULE, Svg

FOOT = 11


# ----------------------------------------------------------------- engine
# docs/isa.md "Overview", 1 (pins, synchroniser, loopback), 2, 2.1 (ticks,
# delay, wrap), 2.4 (FIFOs), 2.6 (line decoder), 3a (DMA), 8 (MAC);
# src/pe_engine.v fetch_addr (the next address is chosen in the same clock
# from hold, PC + 1, trap, jump target, MOV/OUT to PC, restart ORIGIN) and
# the freeze input (a host instruction-memory write stalls the engine).
def engine():
    s = Svg(800, 560, "One PEMU engine: fetch loop and datapath",
            "Clock divider and delay counter decide when an instruction is evaluated. The next fetch "
            "address (PC plus one or wrap, jump target, trap, hold, restart) goes to the 512-word "
            "instruction SRAM, whose word arrives the next clock for decode and execute. Execute "
            "updates X, Y, ISR, OSR, CRC and TIME, writes pins through the pin mapping into PIN_OUT and "
            "PIN_OE, and reads synchronised input pins. The TX and RX FIFOs connect the shift registers "
            "to the host over SPI and to the shared packet RAM through DMA.")
    s.text(16, 28, "One engine: fetch loop and datapath", 18, bold=True)
    s.text(16, 50, "Each of the three engines has its own copy of everything here except the shared "
           "block at bottom right.", 13, GREY)

    # timing control
    s.box(300, 74, 104, 52, ["Clock divider", "tick every", ][:1] + ["CLKDIV + 1 clocks"], size=13)
    s.box(416, 74, 104, 52, ["Delay counter", "counts down"], size=13)
    s.arrow(352, 126, 352, 158)
    s.arrow(468, 126, 468, 158)
    s.text(358, 146, "tick", 12, GREY)
    s.text(474, 146, "zero?", 12, GREY)

    # fetch loop (accent)
    s.box(16, 160, 240, 92, ["Next fetch address", "PC + 1, or wrap to WRAP_BOTTOM", "jump target · trap · hold",
                             "restart at ORIGIN"], ACCENT_FILL, ACCENT, size=14)
    s.box(16, 292, 240, 74, ["Instruction SRAM", "512 × 16 (8 pages of 64)", "address registered"], size=14)
    s.box(300, 160, 220, 92, ["Decode and execute", "8 opcodes, side-set on any", "skip, wake, conditions"],
          size=14)
    s.arrow(136, 252, 136, 290, ACCENT, 2)
    s.path("M256,329 L278,329 L278,232 L298,232", ACCENT, 2, arrow=True)
    s.text(128, 276, "address", 12, ACCENT, "end")
    s.text(272, 276, "word, next clock", 12, ACCENT, "end")
    s.arrow(300, 184, 258, 184, ACCENT, 2)
    s.text(262, 176, "done,", 11, ACCENT)
    s.text(262, 202, "jump", 11, ACCENT)

    # state
    s.rect(300, 272, 220, 228, "#FFFFFF", INK)
    s.text(410, 292, "Engine state", 14, INK, "middle", bold=True)
    cells = (("X", "16 bits"), ("Y", "16 bits"), ("CRC", "16 or 32"), ("TIME", "ticks"),
             ("OSR", "+ count"), ("ISR", "+ count"))
    for i, (n, sub) in enumerate(cells):
        cx, cy = 312 + (i % 2) * 102, 300 + (i // 2) * 40
        s.rect(cx, cy, 94, 32, FILL, RULE, 1, 3)
        s.text(cx + 10, cy + 21, n, 13, INK, bold=True)
        s.text(cx + 86, cy + 21, sub, 11, GREY, "end")
    s.rect(312, 438, 94, 50, "#FFFFFF", INK, 1.25, 3)
    s.text(359, 458, "TX FIFO", 13, INK, "middle", bold=True)
    s.text(359, 476, "4 × 16", 12, GREY, "middle")
    s.rect(414, 438, 94, 50, "#FFFFFF", INK, 1.25, 3)
    s.text(461, 458, "RX FIFO", 13, INK, "middle", bold=True)
    s.text(461, 476, "4 × 16", 12, GREY, "middle")
    s.arrow(359, 437, 359, 414)
    s.text(366, 430, "pull", 11, GREY)
    s.arrow(461, 412, 461, 435)
    s.text(468, 430, "push", 11, GREY)
    s.line(410, 252, 410, 270, INK, 1.5)

    # pins
    s.box(560, 74, 184, 52, ["PIN_OUT, PIN_OE", "engine 0, 1, 2, then host"], size=13)
    s.box(560, 160, 184, 92, ["Pin mapping", "OUT, SET, side-set bases", "DIFF mirror", "late: pad on falling edge"],
          size=13)
    s.box(560, 292, 184, 74, ["Input path", "2-flop synchroniser", "line decoder, pins 12–14"], size=13)
    s.arrow(520, 206, 558, 206)
    s.arrow(652, 160, 652, 128)
    s.arrow(558, 329, 522, 329)
    s.text(526, 320, "pins", 11, GREY)
    s.rect(760, 74, 24, 292, FILL, GREY, 1.25, 3)
    s.o.append(f'<text x="777" y="220" font-size="13" fill="{INK}" text-anchor="middle" font-weight="700" '
               f'transform="rotate(-90 777 220)">pads</text>')
    s.arrow(744, 100, 758, 100)
    s.arrow(760, 329, 746, 329)

    # host and shared
    s.box(16, 418, 240, 82, ["Host over SPI", "loads programs, sets registers", "writes TX, reads RX"], size=14)
    s.arrow(136, 416, 136, 368)
    s.text(144, 396, "a program write stalls", 11, GREY)
    s.text(144, 409, "the engine for 1 clock", 11, GREY)
    s.arrow(256, 452, 298, 452)
    s.arrow(298, 476, 258, 476)
    s.box(560, 418, 224, 82, ["Shared by all three", "packet RAM, 1,024 words", "DMA channel per engine · MAC"],
          FILL, GREY, size=13, dash="5 3")
    s.arrow(558, 452, 522, 452)
    s.arrow(522, 476, 558, 476)
    s.text(532, 446, "DMA", 11, GREY)

    s.text(16, 530, "Pink: the fetch loop. The next address is chosen in the same clock as the decision, so a "
           "taken jump costs no extra clock.", 12, GREY)
    s.text(16, 548, "Sources: docs/isa.md sections 1, 2, 2.1, 2.4, 2.6, 3a, 8; src/pe_engine.v (fetch_addr, freeze).",
           FOOT, GREY)
    s.save("engine-datapath.svg")


# ------------------------------------------------------ verification flow
# docs/writeup.md (Verification; Protocol draw results; Limits),
# docs/verification.md, stranger/README.md "Rule 8: reruns on the RTL"
# (RTL = model and gate level = RTL on every clock, 30 of 30 attempts),
# docs/fpga.md "At a glance" (Basys 3 bitstream built in CI, not yet loaded).
def verification():
    s = Svg(800, 470, "How PEMU is checked",
            "The specification is executed by the Python reference model. The RTL is run in lockstep with "
            "the model on every clock in constrained-random tests, and formal proofs cover the RTL's pad "
            "timing and eight firmware programs. The gate-level netlist is compared with the RTL. An FPGA "
            "bitstream is built in CI but has not been run on a board. In the stranger test, programs "
            "written by outside agents run on the model, RTL and gate level, and unmodified sigrok "
            "decoders judge the pin traces.")
    s.text(16, 28, "How the chip is checked", 18, bold=True)
    s.text(16, 50, "Arrows point from what is checked to what checks it, or from a design to the next "
           "form of it.", 13, GREY)

    y, h = 196, 84
    s.box(16, y, 106, h, ["Spec", "docs/isa.md"], size=14)
    s.box(146, y, 150, h, ["Reference model", "Python, executes", "the spec"], size=14)
    s.box(386, y, 150, h, ["RTL", "Verilog, src/"], ACCENT_FILL, ACCENT, size=15)
    s.box(626, y, 158, h, ["Gate level", "netlist from", "the layout flow"], size=14)
    s.arrow(122, y + 50, 144, y + 50)
    s.text(341, y + 18, "lockstep,", 12, INK, "middle")
    s.text(341, y + 32, "every clock", 12, INK, "middle")
    s.arrow(298, y + 50, 384, y + 50)
    s.arrow(384, y + 66, 298, y + 66)
    s.text(581, y + 18, "same pins,", 12, INK, "middle")
    s.text(581, y + 32, "every clock", 12, INK, "middle")
    s.arrow(538, y + 50, 624, y + 50)

    s.box(146, 74, 210, 62, ["Constrained random", "150 seeds in CI"], size=14)
    s.path(f"M251,136 L251,160 L341,160 L341,{y + 4}", GREY, 1.25, dash="4 3")
    s.box(386, 74, 226, 62, ["Formal proofs on the RTL", "pad timing · 8 programs"], size=14)
    s.arrow(461, y - 2, 461, 138)
    s.box(640, 74, 144, 62, ["FPGA board", "built in CI,", "not yet run"], "#FFFFFF", GREY, size=13,
          dash="5 3", color=GREY)
    s.path(f"M520,{y} L520,166 L712,166 L712,138", GREY, 1.25, dash="4 3", arrow=True)

    # stranger lane
    yl = 330
    s.line(16, yl - 18, 784, yl - 18, RULE, 1)
    s.text(16, yl + 4, "Programs written by outsiders, judged by someone else's decoder", 15, bold=True)
    b = yl + 22
    s.box(16, b, 170, 76, ["Stranger test", "outside agent writes", "the program"], size=14)
    s.box(226, b, 170, 76, ["Run it", "model, RTL over SPI,", "gate level"], size=14)
    s.box(436, b, 150, 76, ["Pin trace", "every clock"], size=14)
    s.box(626, b, 158, 76, ["sigrok decoder", "unmodified", "→ pass or fail"], ACCENT_FILL, ACCENT, size=14)
    for x1, x2 in ((186, 224), (396, 434), (586, 624)):
        s.arrow(x1, b + 38, x2, b + 38)
    yr = y + h + 14
    s.path(f"M221,{y + h + 2} L221,{yr} L705,{yr} L705,{y + h + 2}", GREY, 1.25, dash="4 3")
    s.line(461, y + h + 2, 461, yr, GREY, 1.25, dash="4 3")
    s.arrow(311, yr, 311, b - 2, GREY, 1.25, dash="4 3")
    s.text(318, yr + 14, "the same three", 12, GREY)

    s.text(16, 456, "Sources: docs/writeup.md (Verification, Protocol draw results), docs/verification.md, "
           "stranger/README.md (Rule 8), docs/fpga.md.", FOOT, GREY)
    s.save("verification-flow.svg")


# ------------------------------------------------------ pad late-write fix
# src/pe_core.v (pad_if_low/pad_if_high, pin_neg, pin_pad) and commit 2cf4d4d
# "A7: glitch-free late-write pad drive": the old pad mux
#   pad = (late & neg) | (~late & out)
# could pulse when pin_out and pin_late changed at the same rising edge; the
# new one is pad = if_low | (if_high & neg) with the codes early 0 = 00,
# late = 01, early 1 = 11, so between any two codes the bits move the same way.
# Conceptual drawing: skews exaggerated.
def pad():
    s = Svg(800, 520, "Late pin writes: the pad multiplexer before and after the fix",
            "A pin driving 1 receives a late write of 0, which should reach the pad at the falling edge. "
            "Before: the pad multiplexer selected between PIN_OUT and the falling-edge copy using the late "
            "flag; PIN_OUT and the flag change at the same rising edge, so clock-to-Q skew can let the pad "
            "dip low early. After: two registered controls encode early 0, late and early 1 as 00, 01, 11, "
            "so only one control moves here and the pad stays high until the falling edge.")
    s.text(16, 28, "Late pin writes: the pad multiplexer before and after the fix", 18, bold=True)
    s.text(16, 50, "A pin at 1 gets a late write of 0 (mov pins, src late). The pad should fall at the falling "
           "edge, half a clock later. Skews exaggerated.", 13, GREY)

    def panel(x0, title, formula, sigs, glitch):
        s.text(x0, 86, title, 15, ACCENT if glitch else INK, bold=True)
        s.text(x0, 106, formula, 12, INK, mono=True)
        lx, tx, u = x0, x0 + 96, 72          # label column, trace start, units
        rise, fall = tx + u, tx + 2 * u      # rising edge, then falling edge
        rows = [("clk", [(0, 0), (1, 0), (1, 1), (2, 1), (2, 0), (3, 0), (3, 1), (3.5, 1)])] + sigs
        for i, (name, pts) in enumerate(rows):
            yb = 140 + i * 48
            hi, lo = yb, yb + 24
            s.text(lx, yb + 17, name, 13, INK if name != "pad" else ACCENT, bold=name == "pad", mono=name != "pad")
            poly = []
            for k, (t, v) in enumerate(pts):
                y = hi if v else lo
                if poly and poly[-1][1] != y:
                    poly.append((tx + t * u, y))
                poly.append((tx + t * u, y))
            col = ACCENT if name == "pad" else INK
            s.poly(poly, col, 2.25 if name == "pad" else 1.75)
        ybot = 140 + len(rows) * 48 - 16
        s.line(rise, 132, rise, ybot, GREY, 1, dash="3 3")
        s.line(fall, 132, fall, ybot, GREY, 1, dash="3 3")
        s.text(rise - 4, 128, "rising", 11, GREY, "end")
        s.text(fall + 4, 128, "falling", 11, GREY)
        return ybot

    t1, t2 = 1.0, 1.0  # the rising edge in panel units
    k = 0.22           # exaggerated clock-to-Q skew between two flops
    before = [("pin_out", [(0, 1), (t1 + 0.06, 1), (t1 + 0.06, 0), (3.5, 0)]),
              ("pin_late", [(0, 0), (t1 + 0.06 + k, 0), (t1 + 0.06 + k, 1), (3.5, 1)]),
              ("pin_neg", [(0, 1), (2.06, 1), (2.06, 0), (3.5, 0)]),
              ("pad", [(0, 1), (t1 + 0.06, 1), (t1 + 0.06, 0), (t1 + 0.06 + k, 0), (t1 + 0.06 + k, 1),
                       (2.06, 1), (2.06, 0), (3.5, 0)])]
    after = [("if_low", [(0, 1), (t2 + 0.06, 1), (t2 + 0.06, 0), (3.5, 0)]),
             ("if_high", [(0, 1), (3.5, 1)]),
             ("pin_neg", [(0, 1), (2.06, 1), (2.06, 0), (3.5, 0)]),
             ("pad", [(0, 1), (2.06, 1), (2.06, 0), (3.5, 0)])]
    yb = panel(16, "Before", "pad = late ? neg : out", before, True)
    panel(416, "After (shipped)", "pad = if_low | (if_high & neg)", after, False)
    s.line(400, 76, 400, yb + 20, RULE, 1)
    # mark the glitch
    gx = 16 + 96 + 72 * (t1 + 0.06)
    s.rect(gx - 4, 140 + 4 * 48 - 8, 72 * k + 8, 44, "none", ACCENT, 1.5, 3, dash="3 2")
    s.text(gx + 72 * k + 10, 140 + 4 * 48 + 40, "early low pulse", 12, ACCENT, bold=True)

    yt = yb + 46
    s.line(16, yt - 18, 784, yt - 18, RULE, 1)
    s.text(16, yt + 2, "Before:", 13, INK, bold=True)
    s.text(76, yt + 2, "pin_out and the late flag both change at the rising edge. If pin_out falls first, the "
           "multiplexer", 13)
    s.text(76, yt + 20, "briefly selects the new 0 before it switches to the falling-edge copy.", 13)
    s.text(16, yt + 46, "After:", 13, INK, bold=True)
    s.text(76, yt + 46, "two registered controls per pad: early 0 = 00, late = 01, early 1 = 11 "
           "(if_low, if_high).", 13)
    s.text(76, yt + 64, "Between any two codes the bits move the same way, so skew between them cannot "
           "make the output pulse.", 13)
    s.text(16, 508, "Sources: src/pe_core.v (pad_if_low, pad_if_high, pin_pad); commit 2cf4d4d; the A7 "
           "regression in test/test_cosim.py records every pad transition.", FOOT, GREY)
    s.save("pad-late-write-fix.svg")


# -------------------------------------------------------- stranger protocol
# stranger/README.md "Stranger test 2" (pre-registration tag, pool of 28,
# drand quicknet round 34621612 at 18:30 UTC, draw.py, model, judges,
# results published in full) and "Rule 8"; docs/writeup.md "Protocol draw
# results" (what the agent could read, verdicts 10/10 and 9/10).
def stranger():
    s = Svg(800, 490, "The stranger test protocol",
            "Rules and the pool of 28 eligible sigrok decoders are committed and tagged before the draw. "
            "A public drand beacon round that did not yet exist selects ten protocols. For each, a fresh "
            "AI agent in a sandbox made from the pre-registration commit writes the firmware and host "
            "script with no human help. The program runs on the reference model and, separately, on the "
            "RTL over SPI. Unmodified sigrok decoders judge the pin traces, and every result is published.")
    s.text(16, 28, "The stranger test: pre-registered draw, blind agent, sigrok judge", 18, bold=True)
    s.text(16, 50, "Second draw, 7 December 2026. Steps run left to right; nothing after the draw "
           "changes the rules.", 13, GREY)

    w, h, g, y1 = 176, 116, 22, 78
    steps = (("1  Pre-register", ["rules, pool of 28", "decoders, manual", "tagged in git"]),
             ("2  Public draw", ["drand round", "34621612, a future", "round; picks 10"]),
             ("3  Blind agent", ["fresh session each,", "no project history,", "no human help"]),
             ("4  Run", ["reference model;", "RTL with host over", "SPI (separately)"]))
    for i, (head, sub) in enumerate(steps):
        x = 16 + i * (w + g)
        acc = i == 2
        s.box(x, y1, w, h, [head] + sub, ACCENT_FILL if acc else "#FFFFFF", ACCENT if acc else INK, size=14)
        if i < 3:
            s.arrow(x + w + 1, y1 + h / 2, x + w + g - 1, y1 + h / 2)

    # what the agent sees
    ya = y1 + h + 26
    x3 = 16 + 2 * (w + g)
    s.rect(16, ya, 740, 92, "#FFFFFF", ACCENT, 1.25, 4, dash="5 3")
    s.text(28, ya + 22, "Inside the agent's sandbox (made from the pre-registration commit)", 13, ACCENT,
           bold=True)
    s.text(28, ya + 44, "Can read: the manual, example programs, assembler, reference model, judge and "
           "target sigrok decoder.", 13)
    s.text(28, ya + 64, "Must deliver: firmware that does the protocol work and a host script that only "
           "loads it and supplies data.", 13)
    s.text(28, ya + 82, "No access to later commits, other agents or a person.", 13, GREY)
    s.line(x3 + w / 2, y1 + h, x3 + w / 2, ya, ACCENT, 1.25, dash="3 3")

    # judging
    yj = ya + 92 + 30
    s.box(16, yj, 240, 90, ["5  Judge", "unmodified sigrok decoder", "on the recorded pins"],
          ACCENT_FILL, ACCENT, size=14)
    s.box(280, yj, 240, 90, ["6  Publish everything", "grades, transcripts,", "failures included"], size=14)
    s.box(544, yj, 240, 90, ["Result, test 2", "model: 10/10, sigrok-cli", "RTL: 9/10, decoder harness"], FILL, GREY,
          size=14)
    s.arrow(256, yj + 45, 278, yj + 45)
    s.arrow(520, yj + 45, 542, yj + 45)
    x4 = 16 + 3 * (w + g)
    s.path(f"M{x4 + w / 2},{y1 + h} L{x4 + w / 2},{y1 + h + 12} L{770},{y1 + h + 12} "
           f"L{770},{yj - 12} L136,{yj - 12} L136,{yj - 2}", INK, 1.5, arrow=True)
    s.text(16, yj + 114, "RTL failure: FlexRay. Its host refills the FIFO over SPI more slowly than the "
           "program consumes it (docs/writeup.md).", 12, GREY)
    s.text(16, 478, "Sources: stranger/README.md (Stranger test 2, Results of test 2, Rule 8), "
           "stranger/prompt.txt, docs/writeup.md.", FOOT, GREY)
    s.save("stranger-protocol.svg")


if __name__ == "__main__":
    engine()
    verification()
    pad()
    stranger()
