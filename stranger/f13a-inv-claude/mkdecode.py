"""Writes stranger/f13a/decode.pasm (run from the repository root): the hand-written code, the generated mod-5 and syndrome tables, and the page padding."""
import re

INV = {1: 1, 2: 3, 3: 2, 4: 4}
POS = {1: 2, 2: 1, 3: 0, 4: 5}   # RAM slot of r_w: the digits are stored r3 r2 r1 r6 r5 r4


def gw(lbl):
    return f"""{lbl}:
    mov osr, crc            ; next ring word -> X
    out y, 7                ; slot = P mod 128
    mput mac.rd, y
    mget x, mac.rdq
    skip xneg               ; bit 15 set: written by engine 0
    jmp {lbl}
    mput mac.pw, y
    mput mac.wr, y          ; mark the slot empty (its index has bit 15 clear)
    mov y, ~crc
    jmp y--, {lbl}_i
{lbl}_i:
    mov crc, ~y             ; P += 1
"""


def data(lbl, pw, names, evt):
    return gw(lbl) + f"""    mov osr, x
    out y, 9                ; {names[0]} {names[1]} {names[2]} ({names[0]} in bits 8:6)
    out null, 4
    out x, 1                ; bit 13: 1 = three symbols, 0 = an event
    jmp !x, {evt}
    set x, {pw}
    mov x, ~x
    mput mac.pw, x          ; {1023 - pw}
    mov osr, y
    out x, 3
    mput mac.wr, x          ; {names[2]}
    out x, 3
    mput mac.wr, x          ; {names[1]}
    out x, 3
    mput mac.wr, x          ; {names[0]}
"""


pages = []

pages.append("""; ================================================================ page 0
    ljmp init

; ---- hunt: wait for a START event
""" + gw("hunt") + """    set y, 1
    mov y, ::y              ; 0x8000 START
    jmp x!=y, hunt
    mov crc, crc swap
    mov crc, null           ; bytes due = 0: the header block is next
    mov crc, crc swap
    ljmp block
evt:                        ; an event where a symbol was due
    ljmp bad
""")

pages[-1] += ("""
; ---- one block: two words of three symbols
block:
""" + data("w1", 5, ("r1", "r2", "r3"), "evt") + """    ljmp blk2
""")

pages.append("""; ================================================================ page 1
blk2:
""" + data("w2", 2, ("r4", "r5", "r6"), "evt2") + """    set x, 11
    mov x, ~x
    mput mac.pa, x          ; WS
    set x, 5
    mov x, ~x
    mput mac.pb, x          ; r
    set x, 1
    mput mac.bias, x        ; ACC = 0
    set x, 6
    mput mac.run, x
    mget x, mac.acc0        ; (r1+r2+r3+r4+r5) + 32 (r1+2r2+3r3+4r4+r6)
    mov osr, x
    out y, 5                ; A' = r1+r2+r3+r4+r5   (0..20)
    out x, 6                ; B' = r1+2r2+3r3+4r4+r6 (0..44)
    page 2
    mov pc, x               ; B' mod 5
evt2:
    ljmp bad
""")

# page 3: B' mod 5 table, then stubs that dispatch on A'
p3 = "; ================================================================ page 2\n; B' (0..44) -> B = B' mod 5\n"
p3 += "".join(f"    jmp bm{v % 5}                 ; B'={v}\n" for v in range(45))
for k in range(5):
    p3 += f"bm{k}:\n    set x, {k}\n    page 3\n    mov pc, y               ; A' mod 5\n"
pages.append(p3)

# page 4: A' mod 5 table, then stubs that dispatch on 5A + B
p4 = "; ================================================================ page 3\n; A' (0..20) -> A = A' mod 5; then entry 2 (5A + B) of the syndrome table\n"
p4 += "".join(f"    jmp am{v % 5}                 ; A'={v}\n" for v in range(21))
for k in range(5):
    p4 += f"am{k}:\n    set y, {5 * k}\n    mov x, x + y\n    mov x, x + x\n    page 4\n    mov pc, x\n"
pages.append(p4)

# page 5: syndrome table
p5 = """; ================================================================ page 4
; entry 2 (5A + B): X = 0 (r1..r4 unchanged: A = 0, or the wrong symbol is
; r5 or r6) or X = (A - 1) * 8 + slot + 1, slot = RAM place of r_w,
; w = B * inv(A) mod 5: r_w := (r_w - A) mod 5
"""
for a in range(5):
    for b in range(5):
        w = b * INV[a] % 5 if a else 0
        code = (a - 1) * 8 + POS[w] + 1 if a and w else 0
        p5 += f"    set x, {code:2d}              ; A={a} B={b}" + (f" w={w}" if a else "") + "\n    jmp fixs\n"
p5 += "fixs:\n    ljmp fix\n"
pages.append(p5)

pages.append("""; ================================================================ page 5
fix:
    jmp !x, vcalc
    mov osr, x
    out y, 3                ; slot + 1
    out x, 2                ; A - 1
    mov isr, x
    set x, 6
    mov x, ~x
    mov x, x + y            ; 1018 + slot
    mput mac.pw, x
    mput mac.rd, x
    mget y, mac.rdq         ; r_w
    mov x, ~isr             ; -A
    mov y, y + x            ; r_w - A
    mov x, y
    skip xneg
    jmp fix2
    set x, 5
    mov y, y + x            ; + 5 if negative
fix2:
    mput mac.wr, y
vcalc:
    set x, 17
    mov x, ~x
    mput mac.pa, x          ; WV
    set x, 5
    mov x, ~x
    mput mac.pb, x
    set x, 1
    mput mac.bias, x
    set x, 6
    mput mac.run, x
    mget x, mac.acc0        ; v = 125 r1 + 25 r2 + 5 r3 + r4
    mov isr, x
    mov osr, x
    out null, 8
    mov x, osr              ; v >> 8
    mov crc, crc swap
    mov y, crc              ; bytes due
    jmp !y, hdr
    mov crc, crc swap
    jmp !x, dok
    ljmp bad                ; a data value above 255
dok:
    push                    ; the byte
    mov crc, crc swap
    jmp y--, dd
dd:
    mov crc, y
    mov crc, crc swap
    jmp !y, fend
    ljmp block
fend:
    ljmp gap
hdr:
    ljmp header
""")

pages.append("""; ================================================================ page 6 (init runs on into page 7)
header:                     ; ISR = v, X = v >> 8, CRC halves swapped
    mov crc, crc swap
    jmp !x, hok
    jmp bad
hok:
    mov x, isr              ; N
    jmp !x, bad
    set y, 17
    skip x>=y
    jmp hok2
    jmp bad                 ; N > 16
hok2:
    mov crc, crc swap
    mov crc, x              ; bytes due = N
    mov crc, crc swap
    set y, 8
    mov y, ::y              ; 0x1000
    mov x, x + y
    mov isr, x
    push                    ; 0x1000 | N
    ljmp block
; ---- after the last block: the high run must be >= 300 (LONG)
""" + gw("gap") + """    set y, 3
    mov y, ::y              ; 0xC000 LONG
    jmp x!=y, bad
    set x, 2
    mov isr, ::x            ; 0x4000 END: the message is complete
    push
    ljmp hunt
; ---- receiver error: report it, drop the frame, hunt for START
bad:
    set x, 4
    mov isr, ::x            ; 0x2000
    push
    ljmp hunt
; ---- init (runs once): MAC, weight tables, P = 0
init:
    set x, 0
    mput mac.cfg, x         ; S = 0, 16-bit signed operands
    set x, 17
    mov x, ~x
    mput mac.pw, x          ; 1006: WV = 5 25 125 0 0 1 (for r3 r2 r1 r6 r5 r4)
    set y, 5
    mput mac.wr, y
    set y, 25
    mput mac.wr, y
    mov x, y
    mov y, y + x
    mov y, y + x
    mov y, y + x
    mov y, y + x
    mput mac.wr, y          ; 125
    set y, 0
    mput mac.wr, y
    mput mac.wr, y
    set y, 1
    mput mac.wr, y          ; 1011
    set x, 16
    mov x, x + x            ; 32
    mov y, y + x
    mov y, y + x
    mov y, y + x
    mput mac.wr, y          ; 1012: WS = 97 65 33 32 1 129 (A' + 32 B' weights)
    set y, 1
    mov y, y + x
    mov y, y + x
    mput mac.wr, y          ; 65
    set y, 1
    mov y, y + x
    mput mac.wr, y          ; 33
    mov y, x
    mput mac.wr, y          ; 32
    set y, 1
    mput mac.wr, y          ; 1
    mov y, y + x
    mov y, y + x
    mov y, y + x
    mov y, y + x
    mput mac.wr, y          ; 1017: 129
    mov crc, null           ; P = 0
    ljmp hunt
""")

HEADER = """; QUINTRUN receiver, engine 1: framing and the GF(5) block code.
; Config: CLKDIV 0, ORIGIN 0, OUT_RIGHT, no autopush/autopull.
; Engine 1 owns the MAC (MAC_CTRL = owner 1, EN) and uses it to read and
; write the packet RAM:
;   0..127      ring of words from engine 0 (edges.pasm): three symbols
;               (1111111 s1 s2 s3), or an event (0x8000 START, 0xC000 LONG,
;               0x9000 BADRUN). A slot holding a word with bit 15 clear is
;               empty: this program writes the slot's index back after reading.
;   1006..1011  WV = 5 25 125 0 0 1        value weights
;   1012..1017  WS = 97 65 33 32 1 129     A' + 32 B' weights
;   1018..1023  the block's symbols, in the order r3 r2 r1 r6 r5 r4
; (address 1023-k is made with "set x, k" + "mov x, ~x": the MAC uses bits 9:0;
; the weights are written by init, at the end of this file)
; Registers: CRC V = P, the ring read count (slot = P mod 128);
;            CRC H = bytes still due in this frame (0: the header is next).
; Per block: A' and B' come from one MAC dot product; jump tables reduce
; them mod 5 and look up the correction for (A, B); the value is a second
; dot product.
; Output words (RX FIFO -> DMA channel 1 -> RAM from word 128):
;   0x1000 | N   frame header        v   one byte (0..255)
;   0x4000       end: the high run after the frame is >= 300, message complete
;   0x2000       receiver error: the frame in progress is dropped
; Jumps stay inside a 64-word page; "nop" lines are padding that never runs.

"""


def words(text):
    n = 0
    for raw in text.splitlines():
        t = re.split(r";|//", raw, maxsplit=1)[0].strip()
        t = re.sub(r"^([A-Za-z_]\w*):\s*", "", t)
        if not t or (t.startswith('.') and not t.startswith('.word')):
            continue
        n += 2 if t.split()[0] == 'ljmp' else 1
    return n


out = HEADER
for i, p in enumerate(pages):
    n = words(p)
    if i < len(pages) - 1:
        assert n <= 64, (i, n)
        p += "".join("    nop\n" for _ in range(64 - n))
    print(f"page {i}: {n} words")
    out += p + "\n"
open('stranger/f13a/decode.pasm', 'w').write(out)
