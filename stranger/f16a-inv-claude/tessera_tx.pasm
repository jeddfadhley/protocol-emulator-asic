; TESSERA-1 sender, one engine (engine 0), CLKDIV 1: one tick = 2 clocks,
; T = 1 us = 50 clocks = 25 ticks.
;
; Configuration (handin.py): SET_BASE 0, SET_COUNT 1 (LINE = pin 0),
; SHIFT: AUTOPULL, PULL_THRESH 16, OUT MSB first, CRC_OUT; CRCPOLY 0x9A70
; (0x9A7 left-justified). The TX FIFO is fed by DMA channel 0 with the frame
; bits C L D0 D1 ... packed MSB first in 16-bit words.
;
; Registers during a frame:
;   Y   = (bits of R still to fetch) - 1; R = 20 + 8L. Decremented once per
;         fetched bit. When Y == 11 the next bit is the first CRC bit: the
;         fetch then loads OSR from the CRC (left-justified, low 4 bits 0, so
;         the padding bit, if any, comes out as 0). Y < 0 at the end of a
;         codeword means all R bits were sent: send END.
;   X   = the fetched bit / scratch.
;   OSR = the bits (data, then CRC).
;
; Every fetch is 5 instructions, 5 ticks, the same on every path (skip).

; ---------------------------------------------------------------- page 0
idle:
    set x, 11               ; ISR <- 01011 01001 01000 0 = 0x5A50
    in x, 5
    set x, 9
    in x, 5
    set x, 8
    in x, 5
    in null, 1
    mov crc, isr            ; CRC = 0x5A5 left-justified
    set flag, 0             ; flag 0: idle, between frames
    pull block              ; first word: C(4) L(4) D0(8); line stays low
    clr flag, 0
    mov x, osr
    out null, 4
    out y, 4                ; Y = L  (out n>1 does not feed the CRC)
    mov osr, x              ; put the word back, OSR full again
    set x, 1
    mov y, y + x            ; L + 1
    mov isr, null
    in y, 5
    in null, 3
    mov y, isr              ; 8(L+1) = R - 12
    set x, 11
    mov y, y + x            ; Y = R - 1
    ; SYNC: high 5T = 125 ticks, low 1T = 25 ticks
    set pins, 1 [31]        ; 32
    nop [31]                ; 64
    nop [31]                ; 96
    nop [28]                ; 125
    set pins, 0 [22]        ; 23
    ljmp top                ; 2 -> top at 25 ticks after the fall

end:                        ; END: high 4T = 100 ticks
    set pins, 1 [31]        ; 32
    nop [31]                ; 64
    nop [31]                ; 96
    nop [3]                 ; 100
    set pins, 0             ; END falls; inter-frame gap from here
    set x, 15
gap:
    nop [31]
    jmp x--, gap [31]       ; 16 x 64 ticks = 2048 clocks of low
    jmp idle                ; + ~24 ticks of setup before the next SYNC

    ; pad to the end of page 0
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
    nop
    nop
    nop
    nop
    nop

; ---------------------------------------------------------------- page 1
; one codeword per pass; ticks counted from the rise (t = 0)
top:
    set pins, 1             ; t0: rise
    set x, 11               ; t1..5: fetch bit 1
    skip x!=y
    mov osr, crc
    out x, 1
    jmp y--, fa
fa: jmp !x, d0              ; t6
    set x, 11               ; t7..11: fetch bit 2 (after 1)
    skip x!=y
    mov osr, crc
    out x, 1
    jmp y--, fb
fb: jmp !x, d10             ; t12
    set x, 11               ; t13..17: fetch bit 3 (after 11)
    skip x!=y
    mov osr, crc
    out x, 1
    jmp y--, fc
fc: jmp !x, d110            ; t18
    set x, 11               ; t19..23: fetch bit 4 (after 111)
    skip x!=y
    mov osr, crc
    out x, 1
    jmp y--, fe
fe: nop [31]                ; t24: 1110 / 1111, H = 3: fall at 75
    nop [18]
    set pins, 0             ; t75
    jmp !x, g1              ; x=0: 1110, G = 1 (g1 at fall+2)
    jmp g2                  ; x=1: 1111, G = 2 (g2 at fall+3)

d0: set x, 11               ; t7..11: fetch bit 2 (after 0)
    skip x!=y
    mov osr, crc
    out x, 1
    jmp y--, ff
ff: nop [12]                ; t12: 00 / 01, H = 1: fall at 25
    set pins, 0             ; t25
    jmp !x, g1              ; 00: G = 1
    jmp g2                  ; 01: G = 2

d10: nop [31]               ; t13: 10, H = 2: fall at 50
    nop [4]
    set pins, 0             ; t50
    jmp g1                  ; G = 1

d110: nop [30]              ; t19: 110, H = 2: fall at 50
    set pins, 0 [1]         ; t50
    jmp g2                  ; G = 2

g1: mov x, y                ; fall+2
    skip !xneg              ; Y < 0: all R bits sent
    jmp done1
    jmp top [19]            ; fall+5..24 -> rise at fall+25

g2: mov x, y                ; fall+3
    skip !xneg
    jmp done2
    nop [31]                ; fall+6..37
    jmp top [11]            ; fall+38..49 -> rise at fall+50

done1: nop [17]             ; fall+5..22
    ljmp end                ; fall+23,24 -> END rises at fall+25

done2: nop [31]             ; fall+6..37
    nop [9]                 ; fall+38..47
    ljmp end                ; fall+48,49 -> END rises at fall+50
