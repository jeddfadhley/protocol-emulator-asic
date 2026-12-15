"""Generates rx.pasm (the RUNTRIT receiver) with its pages laid out.

Development tool only: handin.py loads the generated rx.pasm. Run
    python3 stranger/f03a/gen.py
from the repository root (it needs sw/ on the path only to check the result).

Tick convention: tick 0 of a run is the tick at which an instruction first
sees the run's level (a WAIT that completes, or a poll that sees it). A run
of n samples ends at tick n. All code below is straight-line with exact
delays, so each comment gives the tick at which the instruction executes.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PAGE = 64


def high_chain(prefix, first, last, edge_target, after):
    """1-tick polls of a HIGH run at ticks first..last: `jmp pin` stays in
    the chain while the line is high; the fall-through (`jmp edge_target`)
    runs at tick 1 after the edge, so edge_target starts at tick 2."""
    out = []
    for t in range(first, last + 1):
        nxt = f"{prefix}_{t + 1}" if t < last else after
        out.append(f"{prefix}_{t}: jmp pin, {nxt}        ; tick {t}")
        out.append(f"    jmp {edge_target}")
    return out


def bits(v):
    return [(v >> 2) & 1, (v >> 1) & 1, v & 1]


def page0():
    p = []
    p += ["    ljmp INIT                 ; restart enters at word 0",
          "TRAP: mov pc, y               ; every timeout lands here, Y = continuation (page 0)"]
    # trap continuations of the HIGH runs: stubs into pages 1-3 (2 ticks)
    for a in range(3):
        for w in range(2):
            p.append(f"S{a}{w}: ljmp C{a}{w}")
    p += ["ERR0: mov isr, ~null          ; error marker 0xFFFF",
          "    push",
          "HALT0: jmp HALT0"]
    # LOW run (first trit of a pair), trap after window 0 at tick 58 -> here at 60
    p += ["CL0: set y, A_CL1 [8]           ; 60..68",
          "    jmp pin, ERR0             ; 69: edge in 59..69",
          "    jmp pin, EL1              ; 70",
          "    jmp pin, EL1              ; 71",
          "    jmp pin, EL1              ; 72",
          "    jmp pin, EL1              ; 73",
          "    wait 1 pin 0 timeout      ; 74..90, trap at 90",
          "EL1: ljmp H1                  ; tick 1,2 -> H1 at tick 3"]
    # trap at 90 -> handler 91 -> here at 92
    p += ["CL1: set y, N_CL2              ; 92",
          "    mov y, ~y [3]             ; 93..96 (low 6 bits = CL2)",
          "    jmp pin, ERR0             ; 97: edge in 91..97"]
    p += [f"    jmp pin, EL2              ; {t}" for t in range(98, 106)]
    p += ["    wait 1 pin 0 timeout      ; 106..122, trap at 122",
          "EL2: ljmp H2"]
    # trap at 122 -> 124: the frame ends here unless an edge comes by 399
    p += ["CL2: ljmp FE                  ; 124,125 -> FE at 126"]
    # LOW run entry, at tick 12 of the run
    p += ["L:  jmp x--, L1               ; 12  (X counts 3 per low run)",
          "L1: jmp x--, L2               ; 13",
          "L2: jmp x--, L3               ; 14",
          "L3: set y, A_CL0 [25]          ; 15..40",
          "    jmp pin, ERR0             ; 41: edge at or before 41",
          "    wait 1 pin 0 timeout      ; 42..58, trap at 58",
          "EL0: ljmp H0                  ; tick 1,2 -> H0 at tick 3"]
    return p


def page_h(a):
    """HIGH run (second trit of a pair), first trit a; entered at tick 3."""
    p = [f"H{a}: set y, A_S{a}0 [31]       ; 3..34",
         "    nop [5]                   ; 35..40",
         f"    jmp pin, H{a}W             ; 41",
         f"    jmp ERR{a + 1}",
         f"H{a}W: wait 0 pin 0 timeout     ; 42..58, trap at 58"]

    def emit(b, entry):
        v = 3 * a + b
        if v > 7:
            return [f"E{a}{b}: jmp ERR{a + 1}            ; pair (2,2)"]
        src = ["null", "osr"]
        out = [f"E{a}{b}: in {src[bits(v)[0]]}, 1          ; tick {entry}  v={v}"]
        out += [f"    in {src[x]}, 1" for x in bits(v)[1:]]
        d = 12 - (entry + 5)            # in e,e+1,e+2; page e+3; jmp e+4 [d]
        out.append(f"    ljmp L [{d}]                ; L at tick 12")
        return out

    p += emit(0, 1)
    # trap at 58 -> 59 handler -> 60,61 stub -> 62
    p += [f"C{a}0: set y, A_S{a}1 [6]       ; 62..68",
          f"    jmp pin, C{a}0P_70         ; 69",
          f"    jmp ERR{a + 1}"]
    p += high_chain(f"C{a}0P", 70, 73, f"E{a}1", f"C{a}0W")
    p += [f"C{a}0W: wait 0 pin 0 timeout   ; 74..90, trap at 90",
          f"    jmp E{a}1"]
    p += emit(1, 2)
    # trap at 90 -> 91 -> 92,93 stub -> 94
    p += [f"C{a}1: set y, A_ERR0 [2]       ; 94..96",
          f"    jmp pin, C{a}1P_98         ; 97",
          f"    jmp ERR{a + 1}"]
    p += high_chain(f"C{a}1P", 98, 105, f"E{a}2", f"C{a}1W")
    p += [f"C{a}1W: wait 0 pin 0 timeout   ; 106..122, trap at 122 -> ERR0",
          f"    jmp E{a}2"]
    p += emit(2, 2)
    p += [f"ERR{a + 1}: mov isr, ~null",
          "    push",
          f"HALT{a + 1}: jmp HALT{a + 1}"]
    return p


def page4():
    """IDLE: wait for START's rising edge and time it (180..220)."""
    p = ["IDLE2: set y, 4 [5]           ; 7..12 (IDLE is in page 5)",
         "IDL: jmp y--, IDL [31]        ; 5 x 32 = 13..172",
         "    set y, A_ERR0 [5]          ; 173..178",
         "    jmp pin, SP_180           ; 179: START at least 180",
         "    jmp ERR4"]
    p += high_chain("SP", 180, 203, "ES", "SW")
    p += ["SW: wait 0 pin 0 timeout     ; 204..220, trap at 220 -> ERR0",
          "    jmp ES",
          "ES: ljmp L [8]                ; 2,3 -> L at tick 12",
          "ERR4: mov isr, ~null",
          "    push",
          "HALT4: jmp HALT4"]
    return p


def page5():
    """Frame end (tick 402 of the >= 400 low run) and start-up."""
    return [
        "INIT: wait 0 pin 0             ; idle low first",
        "    jmp IDLE",
        "FE: mov y, crc                 ; 126: residue of bytes + CRC + pad must be 0",
        "    jmp !y, FE1",
        "    jmp ERR5",
        "FE1: mov y, isr                ; 128: the pad bits left in the ISR must be 0",
        "    jmp !y, FE2",
        "    jmp ERR5",
        "FE2: mov x, ~x                 ; 130: X = 3 g (bits in the frame)",
        "    mov isr, x",
        "    mov osr, x",
        "    out null, 13",
        "    out x, 3                  ; X = 3 g mod 8 = pad",
        "    set y, 3",
        "    skip x<y",
        "    jmp ERR5                  ; pad > 2",
        "    mov osr, ::isr",
        "    out null, 3",
        "    mov x, ::osr              ; X = 3 g >> 3 = nbytes",
        "    set y, 2",
        "    skip x>=y",
        "    jmp ERR5                  ; nbytes < 2",
        "    set y, 17",
        "    skip x<y",
        "    jmp ERR5                  ; nbytes > 16",
        "    set y, 1",
        "    mov y, ::y",
        "    mov x, x + y",
        "    mov isr, x                ; trailer 0x8000 | nbytes",
        "    push                      ; 151",
        "    set y, 6 [22]             ; 152..174",
        "FEL: jmp y--, FEL [31]        ; 7 x 32 = 175..398",
        "    jmp pin, ERR5             ; 399: edge in 123..399",
        "IDLE: wait 1 pin 0            ; from tick 400: START rises (tick 0)",
        "    mov crc, null             ; 1",
        "    set x, 2                  ; 2: X = 2 - 3 (g + 1) at frame end",
        "    mov osr, ~null            ; 3: OSR, a source of 1 bits",
        "    mov isr, null             ; 4",
        "    ljmp IDLE2                ; 5,6 -> IDLE2 at 7",
        "ERR5: mov isr, ~null",
        "    push",
        "HALT5: jmp HALT5",
    ]


def words(lines):
    n = 0
    for ln in lines:
        t = ln.split(";")[0]
        if ":" in t:
            t = t.split(":", 1)[1]
        t = t.strip()
        if t:
            n += 2 if t.startswith("ljmp") else 1
    return n


def build(defines):
    out = ["; RUNTRIT receiver, generated by gen.py. Engine 0, CLKDIV 0, IN_BASE = JMP_PIN = 8,",
           "; autopush 8, CRC_IN with CRCPOLY 0x0700, TIMEOUT 16, RX DMA to packet RAM.",
           ".program runtrit_rx",
           ".trap TRAP"]
    for k, v in sorted(defines.items()):
        out.append(f".define {k} {v}")
    for i, pg in enumerate([page0(), page_h(0), page_h(1), page_h(2), page4(), page5()]):
        n = words(pg)
        if n > PAGE:
            sys.exit(f"page {i}: {n} words")
        out.append(f"; ---- page {i}: {n} words")
        out += pg
        if i < 5:
            out += ["    nop                       ; fill"] * (PAGE - n)
    return "\n".join(out) + "\n"


def main():
    sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
    from pemu import assemble
    names = ["CL0", "CL1", "ERR0"] + [f"S{a}{w}" for a in range(3) for w in range(2)]
    dummy = {f"A_{n}": 0 for n in names}
    dummy["N_CL2"] = 0
    prog = assemble(build(dummy))
    lab = prog.labels
    d = {}
    for n in names:
        if lab[n] >= 32:
            sys.exit(f"{n} at {lab[n]}: set y reaches 0-31 only")
        d[f"A_{n}"] = lab[n]
    d["N_CL2"] = 63 - lab["CL2"]          # mov y, ~y gives CL2 in the low 6 bits
    assert lab["TRAP"] < 64 and lab["CL2"] < 64 and lab["L"] < 64
    text = build(d)
    prog = assemble(text)
    with open(os.path.join(HERE, "rx.pasm"), "w") as f:
        f.write(text)
    print(f"rx.pasm: {len(prog)} words, trap {prog.trap}")


if __name__ == "__main__":
    main()
