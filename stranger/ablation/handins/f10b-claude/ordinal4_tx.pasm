; ORDINAL-4 transmitter (f10b), engine 0, CLKDIV 1: 1 tick = 2 clocks = 40 ns.
; Edges inside a group are 20 ticks apart, groups 50 ticks (last edge to first edge).
; Every group toggles all four wires, so SOF falls, each high nibble rises, each
; low nibble falls and EOF rises: the polarity is fixed by the place in the code.
;
; Host words, MSB first: {len, tag}, then the data bytes two per word.
; Y  = 32 * (data bytes still to come after this byte) + i  (i = 1..16),
;      0 while the check byte is sent.
; ACC = 256 * sum(i * Bi)   (multiply unit, owned by engine 0)
; The comments "; t" count ticks from the last edge of the previous group.
.program ordinal4_tx
; ---------------------------------------------------------------- page 0: framing
.wrap_target
start:
    pull                    ; {len, tag}: idle here between messages
    mov isr, null           ; mac.cfg = 0x308: unsigned A and B, RES = ACC >> 8
    set x, 24
    in x, 5
    set x, 8
    in x, 5
    mput mac.cfg, isr
    mov isr, null
    mput mac.mul, isr       ; ACC = 0
    out isr, 8              ; len
    set x, 1
    in x, 5
    mov y, isr              ; Y = 32 * len + 1
    set pins, 0b0111 [19]   ; SOF = 23 = 3210, falling
    set pins, 0b0011 [19]
    set pins, 0b0001 [19]
    set pins, 0b0000 [10]   ; t 11
byte:                       ; t 11: OSR[15:8] = the byte Bi (or the next word is due)
    pull ifempty
    mov isr, null
    in y, 5
    mput mac.mula, isr      ; A = i
    mov isr, null
    mov x, ::osr
    in x, 8
    mov isr, ::isr          ; Bi * 256
    mput mac.macc, isr      ; t 20: ACC += i * Bi * 256
    nop [26]                ; t 47
    page 1
    out pc, 3               ; t 49: high nibble, page 1 word V >> 1
next:                       ; t 3: a low nibble has been sent
    jmp !y, eof             ; it was the check byte's
    set x, 31
    skip x>=y               ; no data left: go to the check
    jmp more
    ljmp check              ; t 9 at check
more:                       ; t 7
    set x, 30
    mov x, ~x               ; -31
    mov y, y + x            ; one byte fewer to come, i + 1
    jmp byte                ; t 11
eof:                        ; t 4
    nop [31]
    nop [13]                ; t 50: the next set is the first edge
    set pins, 0b1000 [19]   ; EOF = 18 = 3012, rising
    set pins, 0b1001 [19]
    set pins, 0b1011 [19]
    set pins, 0b1111
    set x, 22               ; silence: about 750 ticks = 30 us to the next SOF
gap:
    jmp x--, gap [31]
    jmp start
; padding to the next page (16 words)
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
; ---------------------------------------------------------------- page 1: a nibble, rising
; Word V >> 1 picks the first two wires (a, b); the next OSR bit, V & 1, picks
; which of the two wires left goes last. re<w> / rl<w>: wire w last, entered one
; tick early / on time (so both branches take the same time).
    jmp r01                 ; V = 0, 1
    jmp r02                 ; V = 2, 3
    jmp r03                 ; V = 4, 5
    jmp r10                 ; V = 6, 7
    jmp r12                 ; V = 8, 9
    jmp r13                 ; V = 10, 11
    jmp r20                 ; V = 12, 13
    jmp r21                 ; V = 14, 15
r01:
    set pins, 0b0001 [19]
    set pins, 0b0011 [16]
    out x, 1
    jmp !x, re3             ; 0123
    jmp rl2                 ; 0132
r02:
    set pins, 0b0001 [19]
    set pins, 0b0101 [16]
    out x, 1
    jmp !x, re3             ; 0213
    jmp rl1                 ; 0231
r03:
    set pins, 0b0001 [19]
    set pins, 0b1001 [16]
    out x, 1
    jmp !x, re2             ; 0312
    jmp rl1                 ; 0321
r10:
    set pins, 0b0010 [19]
    set pins, 0b0011 [16]
    out x, 1
    jmp !x, re3             ; 1023
    jmp rl2                 ; 1032
r12:
    set pins, 0b0010 [19]
    set pins, 0b0110 [16]
    out x, 1
    jmp !x, re3             ; 1203
    jmp rl0                 ; 1230
r13:
    set pins, 0b0010 [19]
    set pins, 0b1010 [16]
    out x, 1
    jmp !x, re2             ; 1302
    jmp rl0                 ; 1320
r20:
    set pins, 0b0100 [19]
    set pins, 0b0101 [16]
    out x, 1
    jmp !x, re3             ; 2013
    jmp rl1                 ; 2031
r21:
    set pins, 0b0100 [19]
    set pins, 0b0110 [16]
    out x, 1
    jmp !x, re3             ; 2103
    jmp rl0                 ; 2130
rl0:
    set pins, 0b1110 [18]
    jmp rlast
re1:
    nop
rl1:
    set pins, 0b1101 [18]
    jmp rlast
re2:
    nop
rl2:
    set pins, 0b1011 [18]
    jmp rlast
re3:
    nop
    set pins, 0b0111 [19]
rlast:
    set pins, 0b1111 [31]
    nop [14]                ; t 47
    page 2
    out pc, 3               ; t 49: low nibble, page 2 word V >> 1
; padding to the next page (2 words)
    nop
    nop
; ---------------------------------------------------------------- page 2: a nibble, falling
; Word V >> 1 picks the first two wires (a, b); the next OSR bit, V & 1, picks
; which of the two wires left goes last. fe<w> / fl<w>: wire w last, entered one
; tick early / on time (so both branches take the same time).
    jmp f01                 ; V = 0, 1
    jmp f02                 ; V = 2, 3
    jmp f03                 ; V = 4, 5
    jmp f10                 ; V = 6, 7
    jmp f12                 ; V = 8, 9
    jmp f13                 ; V = 10, 11
    jmp f20                 ; V = 12, 13
    jmp f21                 ; V = 14, 15
f01:
    set pins, 0b1110 [19]
    set pins, 0b1100 [16]
    out x, 1
    jmp !x, fe3             ; 0123
    jmp fl2                 ; 0132
f02:
    set pins, 0b1110 [19]
    set pins, 0b1010 [16]
    out x, 1
    jmp !x, fe3             ; 0213
    jmp fl1                 ; 0231
f03:
    set pins, 0b1110 [19]
    set pins, 0b0110 [16]
    out x, 1
    jmp !x, fe2             ; 0312
    jmp fl1                 ; 0321
f10:
    set pins, 0b1101 [19]
    set pins, 0b1100 [16]
    out x, 1
    jmp !x, fe3             ; 1023
    jmp fl2                 ; 1032
f12:
    set pins, 0b1101 [19]
    set pins, 0b1001 [16]
    out x, 1
    jmp !x, fe3             ; 1203
    jmp fl0                 ; 1230
f13:
    set pins, 0b1101 [19]
    set pins, 0b0101 [16]
    out x, 1
    jmp !x, fe2             ; 1302
    jmp fl0                 ; 1320
f20:
    set pins, 0b1011 [19]
    set pins, 0b1010 [16]
    out x, 1
    jmp !x, fe3             ; 2013
    jmp fl1                 ; 2031
f21:
    set pins, 0b1011 [19]
    set pins, 0b1001 [16]
    out x, 1
    jmp !x, fe3             ; 2103
    jmp fl0                 ; 2130
fl0:
    set pins, 0b0001 [18]
    jmp flast
fe1:
    nop
fl1:
    set pins, 0b0010 [18]
    jmp flast
fe2:
    nop
fl2:
    set pins, 0b0100 [18]
    jmp flast
fe3:
    nop
    set pins, 0b1000 [19]
flast:
    set pins, 0b0000
    ljmp next               ; t 3
; padding to the next page (3 words)
    nop
    nop
    nop
; ---------------------------------------------------------------- page 3: the check
; S = 7 + sum(i * Bi) <= 34687.  q = floor(S / 251) = (S * 33421) >> 23, exact over
; that range (check.py verifies it).  S mod 251 = S - 251 q = (S + 5 q) mod 256,
; since it is below 256.
check:                      ; t 9
    mget x, mac.res
    set y, 7
    mov x, x + y            ; X = S
    mput mac.mula, x
    mov isr, null           ; 33421 = 1 00000 10100 01101
    set y, 1
    in y, 1
    in null, 5
    set y, 20
    in y, 5
    set y, 13
    in y, 5
    mput mac.mul, isr
    mov isr, null           ; mac.cfg = 0x317: RES = ACC >> 23
    set y, 24
    in y, 5
    set y, 23
    in y, 5
    mput mac.cfg, isr
    mget y, mac.res         ; q
    mov x, x + y
    mov x, x + y
    mov x, x + y
    mov x, x + y
    mov x, x + y
    mov isr, x
    in null, 8
    mov osr, isr            ; the check in OSR[15:8]
    set y, 0                ; t 38: EOF follows
    nop [8]                 ; t 47
    page 1
    out pc, 3               ; t 49
.wrap
