"""Generates skewpair.pasm (the SKEW-PAIR sender firmware). Run once:
    python3 stranger/f11b/gen.py
The generated .pasm is what handin.py loads; this script only lays the code
out in pages (each cell copy must sit inside one 64-word page) and computes
the padding delays. CLKDIV 0: 1 tick = 1 clock = 1 sample. U = 100 ticks.
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
U = 100


def fetch(p, label=True):
    """Fetch the next 3 stream bits into ISR (ISR = v = 4w + L-1).
    38 ticks on every path. Refill (when the OSR's 8 counted bits are used):
    next data byte from the TX FIFO, else the CRC once (flag 1), else
    zeros (flag 2 is set then; nothing reads it, it only balances the
    path). The end of a message is decided before an even cell's fetch:
    flag 1 set and the OSR used up = the CRC is out."""
    return (f"{p}fetch:" if label else "") + f"""
    mov isr, null
    set x, 2
{p}g:
    jmp !osre, {p}have          ; bits left in the OSR
    skip txdata
    jmp {p}nod
    pull                        ; next data byte (bits 7..0)
    mov osr, ::osr              ; byte now reversed in bits 15..8
    out null, 8                 ; -> reversed byte in bits 7..0 (LSB = MSB of byte)
    mov osr, osr [1]            ; count back to 0: 8 counted bits
    jmp {p}take
{p}nod:
    skip !flag 1                ; CRC already sent?
    set flag, 2                 ;   yes: stream exhausted (zeros follow)
    skip flag 1
    mov osr, ::crc              ;   no: CRC-8, MSB first
    set flag, 1
    jmp {p}take
{p}have:
    nop [7]
{p}take:
    in osr, 1                   ; stream bit -> ISR
    out null, 1                 ; consume it (feeds the CRC unit)
    jmp x--, {p}g
"""


def cell(p, lead_a, lead_b, lag, nxt, d_pad, check):
    s = ""
    if check:   # at a cell-pair boundary: stop when the CRC is out (5 ticks)
        s += f"""
{p}fetch:
    skip !flag 1                ; CRC not loaded yet -> cancel the jump
    jmp {p}f1
    nop [1]
    jmp {p}cont
{p}f1:
    skip !osre                  ; CRC bits left -> cancel the jump
    jmp {p}endq
    nop
{p}cont:
"""
    s += fetch(p, label=not check)
    s += f"""
    mov y, isr                  ; Y = v                      t=-4
    set x, 3
    skip x<y                    ; w = 1 -> cancel the jump
    jmp {p}leada
    set pins, {lead_b}               ; LEAD: B toggles               t=0
    jmp {p}j
{p}leada:
    set pins, {lead_a} [1]           ; LEAD: A toggles               t=0
{p}j:
    mov isr, null               ; t=2
    in y, 2                     ; ISR = L-1
    mov x, isr [31]             ; t=4
    nop [31]                    ; t=36
    nop [30]                    ; t=68 -> loop starts at 99
{p}lp1:
    jmp !x, {p}lag
    nop [31]
    nop [31]
    nop [31]
    jmp x--, {p}lp1 [2]
{p}lag:
    set pins, {lag}                 ; LAG at 100*L
    mov x, ~y [31]
    mov isr, null [31]
    in x, 2 [31]                ; ISR = 3 - (L-1)
    mov x, isr [31]
    nop [{d_pad - 125}]
{p}lp2:
    jmp !x, {p}next
    nop [31]
    nop [31]
    nop [31]
    jmp x--, {p}lp2 [2]
{p}next:
    ljmp {nxt}
"""
    if check:
        s += f"""
{p}endq:
    ljmp ending
"""
    return s


def header():
    return """
idle:
    set flag, 0                 ; ready for a message
    pull                        ; N (from the DMA)
    clr flag, 0
    clr flag, 1
    clr flag, 2
    mov isr, ~null
    in null, 8
    mov crc, isr                ; CRC-8 init 0xFF, left-justified
    mov osr, ::osr
    out null, 8
    mov osr, osr                ; N reversed in bits 7..0, 8 counted bits
    out null, 1                 ; N's top nibble (zeros): CRC only
    out null, 1
    out null, 1
    out null, 1
    set pins, 2 [14]            ; ANNOUNCE: A falls     t=0
    set x, 11
hl1: jmp x--, hl1 [31]
    set pins, 0 [14]            ; B falls               t=400
    set x, 11
hl2: jmp x--, hl2 [31]
    set pins, 1 [14]            ; A rises               t=800
    set x, 11
hl3: jmp x--, hl3 [31]
    set pins, 3 [5]             ; B rises               t=1200
    set x, 16
hl4: jmp x--, hl4 [31]
    ljmp efetch                 ; even check at 1753, lead of cell 0 at 1800
ending:
    set x, 31 [31]              ; gap >= 1000 samples before the next message
el: jmp x--, el [31]
    jmp idle
"""


def pad_page(text):
    """Pad with nops so the next section starts on a page boundary."""
    from pemu import assemble
    stubs = "".join(f"{lab}:\n" for lab in ("efetch", "ofetch", "ending")
                    if f"\n{lab}:" not in text)
    n = len(assemble(text + stubs + "    nop\n")) - 1
    k = (-n) % 64
    return text + "    nop\n" * k


def main():
    import sys
    sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
    # even cell (wires high at start): A leads -> pins 2, B leads -> 1, lag -> 0
    # odd cell (wires low at start):   A leads -> pins 1, B leads -> 2, lag -> 3
    src = ".program skewpair\n"
    src = pad_page(src + header())
    src = pad_page(src + cell("e", 2, 1, 0, "ofetch", 150, True))
    src = src + cell("o", 1, 2, 3, "efetch", 145, False)
    from pemu import assemble
    prog = assemble(src)
    for lab in ("idle", "efetch", "ofetch", "ending"):
        print(lab, prog.labels[lab])
    print(len(prog), "words")
    with open(os.path.join(HERE, "skewpair.pasm"), "w") as f:
        f.write("; GENERATED by gen.py: SKEW-PAIR sender, engine 0, CLKDIV 0, U = 100 clocks\n")
        f.write(src)


if __name__ == "__main__":
    main()
