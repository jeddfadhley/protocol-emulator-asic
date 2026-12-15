; QUINTRUN receiver, engine 1: framing and the GF(5) block code.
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

; ================================================================ page 0
    ljmp init

; ---- hunt: wait for a START event
hunt:
    mov osr, crc            ; next ring word -> X
    out y, 7                ; slot = P mod 128
    mput mac.rd, y
    mget x, mac.rdq
    skip xneg               ; bit 15 set: written by engine 0
    jmp hunt
    mput mac.pw, y
    mput mac.wr, y          ; mark the slot empty (its index has bit 15 clear)
    mov y, ~crc
    jmp y--, hunt_i
hunt_i:
    mov crc, ~y             ; P += 1
    set y, 1
    mov y, ::y              ; 0x8000 START
    jmp x!=y, hunt
    mov crc, crc swap
    mov crc, null           ; bytes due = 0: the header block is next
    mov crc, crc swap
    ljmp block
evt:                        ; an event where a symbol was due
    ljmp bad

; ---- one block: two words of three symbols
block:
w1:
    mov osr, crc            ; next ring word -> X
    out y, 7                ; slot = P mod 128
    mput mac.rd, y
    mget x, mac.rdq
    skip xneg               ; bit 15 set: written by engine 0
    jmp w1
    mput mac.pw, y
    mput mac.wr, y          ; mark the slot empty (its index has bit 15 clear)
    mov y, ~crc
    jmp y--, w1_i
w1_i:
    mov crc, ~y             ; P += 1
    mov osr, x
    out y, 9                ; r1 r2 r3 (r1 in bits 8:6)
    out null, 4
    out x, 1                ; bit 13: 1 = three symbols, 0 = an event
    jmp !x, evt
    set x, 5
    mov x, ~x
    mput mac.pw, x          ; 1018
    mov osr, y
    out x, 3
    mput mac.wr, x          ; r3
    out x, 3
    mput mac.wr, x          ; r2
    out x, 3
    mput mac.wr, x          ; r1
    ljmp blk2
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop

; ================================================================ page 1
blk2:
w2:
    mov osr, crc            ; next ring word -> X
    out y, 7                ; slot = P mod 128
    mput mac.rd, y
    mget x, mac.rdq
    skip xneg               ; bit 15 set: written by engine 0
    jmp w2
    mput mac.pw, y
    mput mac.wr, y          ; mark the slot empty (its index has bit 15 clear)
    mov y, ~crc
    jmp y--, w2_i
w2_i:
    mov crc, ~y             ; P += 1
    mov osr, x
    out y, 9                ; r4 r5 r6 (r4 in bits 8:6)
    out null, 4
    out x, 1                ; bit 13: 1 = three symbols, 0 = an event
    jmp !x, evt2
    set x, 2
    mov x, ~x
    mput mac.pw, x          ; 1021
    mov osr, y
    out x, 3
    mput mac.wr, x          ; r6
    out x, 3
    mput mac.wr, x          ; r5
    out x, 3
    mput mac.wr, x          ; r4
    set x, 11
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
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop

; ================================================================ page 2
; B' (0..44) -> B = B' mod 5
    jmp bm0                 ; B'=0
    jmp bm1                 ; B'=1
    jmp bm2                 ; B'=2
    jmp bm3                 ; B'=3
    jmp bm4                 ; B'=4
    jmp bm0                 ; B'=5
    jmp bm1                 ; B'=6
    jmp bm2                 ; B'=7
    jmp bm3                 ; B'=8
    jmp bm4                 ; B'=9
    jmp bm0                 ; B'=10
    jmp bm1                 ; B'=11
    jmp bm2                 ; B'=12
    jmp bm3                 ; B'=13
    jmp bm4                 ; B'=14
    jmp bm0                 ; B'=15
    jmp bm1                 ; B'=16
    jmp bm2                 ; B'=17
    jmp bm3                 ; B'=18
    jmp bm4                 ; B'=19
    jmp bm0                 ; B'=20
    jmp bm1                 ; B'=21
    jmp bm2                 ; B'=22
    jmp bm3                 ; B'=23
    jmp bm4                 ; B'=24
    jmp bm0                 ; B'=25
    jmp bm1                 ; B'=26
    jmp bm2                 ; B'=27
    jmp bm3                 ; B'=28
    jmp bm4                 ; B'=29
    jmp bm0                 ; B'=30
    jmp bm1                 ; B'=31
    jmp bm2                 ; B'=32
    jmp bm3                 ; B'=33
    jmp bm4                 ; B'=34
    jmp bm0                 ; B'=35
    jmp bm1                 ; B'=36
    jmp bm2                 ; B'=37
    jmp bm3                 ; B'=38
    jmp bm4                 ; B'=39
    jmp bm0                 ; B'=40
    jmp bm1                 ; B'=41
    jmp bm2                 ; B'=42
    jmp bm3                 ; B'=43
    jmp bm4                 ; B'=44
bm0:
    set x, 0
    page 3
    mov pc, y               ; A' mod 5
bm1:
    set x, 1
    page 3
    mov pc, y               ; A' mod 5
bm2:
    set x, 2
    page 3
    mov pc, y               ; A' mod 5
bm3:
    set x, 3
    page 3
    mov pc, y               ; A' mod 5
bm4:
    set x, 4
    page 3
    mov pc, y               ; A' mod 5
    nop
    nop
    nop
    nop

; ================================================================ page 3
; A' (0..20) -> A = A' mod 5; then entry 2 (5A + B) of the syndrome table
    jmp am0                 ; A'=0
    jmp am1                 ; A'=1
    jmp am2                 ; A'=2
    jmp am3                 ; A'=3
    jmp am4                 ; A'=4
    jmp am0                 ; A'=5
    jmp am1                 ; A'=6
    jmp am2                 ; A'=7
    jmp am3                 ; A'=8
    jmp am4                 ; A'=9
    jmp am0                 ; A'=10
    jmp am1                 ; A'=11
    jmp am2                 ; A'=12
    jmp am3                 ; A'=13
    jmp am4                 ; A'=14
    jmp am0                 ; A'=15
    jmp am1                 ; A'=16
    jmp am2                 ; A'=17
    jmp am3                 ; A'=18
    jmp am4                 ; A'=19
    jmp am0                 ; A'=20
am0:
    set y, 0
    mov x, x + y
    mov x, x + x
    page 4
    mov pc, x
am1:
    set y, 5
    mov x, x + y
    mov x, x + x
    page 4
    mov pc, x
am2:
    set y, 10
    mov x, x + y
    mov x, x + x
    page 4
    mov pc, x
am3:
    set y, 15
    mov x, x + y
    mov x, x + x
    page 4
    mov pc, x
am4:
    set y, 20
    mov x, x + y
    mov x, x + x
    page 4
    mov pc, x
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop

; ================================================================ page 4
; entry 2 (5A + B): X = 0 (r1..r4 unchanged: A = 0, or the wrong symbol is
; r5 or r6) or X = (A - 1) * 8 + slot + 1, slot = RAM place of r_w,
; w = B * inv(A) mod 5: r_w := (r_w - A) mod 5
    set x,  0              ; A=0 B=0
    jmp fixs
    set x,  0              ; A=0 B=1
    jmp fixs
    set x,  0              ; A=0 B=2
    jmp fixs
    set x,  0              ; A=0 B=3
    jmp fixs
    set x,  0              ; A=0 B=4
    jmp fixs
    set x,  0              ; A=1 B=0 w=0
    jmp fixs
    set x,  3              ; A=1 B=1 w=1
    jmp fixs
    set x,  2              ; A=1 B=2 w=2
    jmp fixs
    set x,  1              ; A=1 B=3 w=3
    jmp fixs
    set x,  6              ; A=1 B=4 w=4
    jmp fixs
    set x,  0              ; A=2 B=0 w=0
    jmp fixs
    set x,  9              ; A=2 B=1 w=3
    jmp fixs
    set x, 11              ; A=2 B=2 w=1
    jmp fixs
    set x, 14              ; A=2 B=3 w=4
    jmp fixs
    set x, 10              ; A=2 B=4 w=2
    jmp fixs
    set x,  0              ; A=3 B=0 w=0
    jmp fixs
    set x, 18              ; A=3 B=1 w=2
    jmp fixs
    set x, 22              ; A=3 B=2 w=4
    jmp fixs
    set x, 19              ; A=3 B=3 w=1
    jmp fixs
    set x, 17              ; A=3 B=4 w=3
    jmp fixs
    set x,  0              ; A=4 B=0 w=0
    jmp fixs
    set x, 30              ; A=4 B=1 w=4
    jmp fixs
    set x, 25              ; A=4 B=2 w=3
    jmp fixs
    set x, 26              ; A=4 B=3 w=2
    jmp fixs
    set x, 27              ; A=4 B=4 w=1
    jmp fixs
fixs:
    ljmp fix
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop

; ================================================================ page 5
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
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop

; ================================================================ page 6 (init runs on into page 7)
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
gap:
    mov osr, crc            ; next ring word -> X
    out y, 7                ; slot = P mod 128
    mput mac.rd, y
    mget x, mac.rdq
    skip xneg               ; bit 15 set: written by engine 0
    jmp gap
    mput mac.pw, y
    mput mac.wr, y          ; mark the slot empty (its index has bit 15 clear)
    mov y, ~crc
    jmp y--, gap_i
gap_i:
    mov crc, ~y             ; P += 1
    set y, 3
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

