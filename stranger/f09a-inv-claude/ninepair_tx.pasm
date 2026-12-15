; NINEPAIR transmitter, engine 0, CLKDIV 0 (1 tick = 1 clock = 20 ns = 1 sample).
; DATA = pin 0 (SET_BASE 0, SET_COUNT 1). AUTOPULL on, PULL_THRESH 16, MSB first.
;
; Host words per message: n (1..120), then the bits packed MSB first into
; ceil(n/16) 16-bit words. The firmware does everything else: groups of 3,
; pad bits (p), the check A/B, marker, symbol coding, run timing, closing
; run and the inter-frame gap.
;
; Registers during a frame:
;   Y    = payload bits not yet taken from the OSR
;   ISR  = value (0..8) of the pair about to be sent
;   X    = scratch
;   CRC  = V holds A, H holds B (the CRC unit is not stepped: CRC_IN/OUT off)
; Flags: 0 = p>=1, 1 = p==2 (set by the pad bits of the last group);
;        2 = data done (next pair is a check pair or the closing run);
;        3 = C1 sent (next is C2); 4 = C2 sent (next is the closing run).
;
; Run timing: every run is (ticks from its `set pins` to the next `set pins`).
;   high run of pair value v=(a,b): set pins,1 (1) + mov pc (1) + table jmp (1)
;        + 25*a (entry point in the chain) + 47 (nop[31], nop[14]) = 50+25a
;   low run: set pins,0 ... jmp DISP = 26+25b ticks, then exactly D = 24 ticks on
;        every path from DISP to the next `set pins,1`.

; ------------------------------------------------------------- page 0
top:
    pull block              ; header: n
    out y, 16               ; Y = n; OSR now empty, the first data OUT autopulls
    mov crc, null
    mov crc, crc swap       ; H = B = 0
    set x, 1
    mov crc, x              ; V = A = 1
    mov isr, null
    set x, 8
    in x, 4                 ; ISR = 8: the MARKER is the first pair
    set x, 31
gapdl:
    jmp x--, gapdl [31]     ; 32 * 32 = 1024 ticks of idle (part of the gap)
    ljmp EMIT

; --- after DISP found flag 2: 2 (DISP) + 2 (tramp) ticks are already spent
POST:
    skip !flag 4            ; 1
    jmp CLOSE               ; 1
    skip !flag 3            ; 1
    jmp C2                  ; 1   -> 8 ticks spent on reaching C1 / C2 / CLOSE (6)
C1:                         ; A = A + p ; B = B + A ; send A mod 8      (16 ticks)
    set y, 0
    skip !flag 0
    set y, 1
    skip !flag 1
    set y, 2                ; Y = p
    mov x, crc              ; A
    mov x, x + y            ; A + p
    mov crc, x              ; V = A'
    mov isr, null
    in x, 3                 ; ISR = A' mod 8
    mov crc, crc swap       ; V = B, H = A'
    mov x, x + crc          ; B + A'
    mov crc, x              ; V = B' (stays in V for C2)
    set flag, 3
    ljmp EMIT               ; 2      -> 8 + 16 = 24 = D
C2:                         ; send B mod 8                              (6 + 10)
    mov x, crc
    mov isr, null
    in x, 3
    set flag, 4 [10]
    ljmp EMIT               ;        -> 8 + 16 = 24 = D
CLOSE:                      ; reached after 6 ticks; X = 5p + 8
    set x, 8 [13]
    skip !flag 0
    set x, 13
    skip !flag 1
    set x, 18               ; 18 ticks -> 6 + 18 = 24 = D
    set pins, 1 [4]         ; closing run: 5 + 5*(5p+9) = 50 + 25p
cldl:
    jmp x--, cldl [4]
    set pins, 0             ; idle: the gap starts
    clr flag, 0
    clr flag, 1
    clr flag, 2
    clr flag, 3
    clr flag, 4
    jmp top

; padding: page 1 must start at word 64 (the table is reached by mov pc, isr)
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

; ------------------------------------------------------------- page 1
table:                      ; word 64 + v, v = 3a + b
    jmp H0_a0               ; 0 (S,S)
    jmp H1_a0               ; 1 (S,M)
    jmp H2_a0               ; 2 (S,L)
    jmp H0_a1               ; 3 (M,S)
    jmp H1_a1               ; 4 (M,M)
    jmp H2_a1               ; 5 (M,L)
    jmp H0_a2               ; 6 (L,S)
    jmp H1_a2               ; 7 (L,M)
    jmp H2_a2               ; 8 (L,L) MARKER

H0_a2: nop [24]
H0_a1: nop [24]
H0_a0: nop [31]
    nop [14]
    set pins, 0 [24]        ; low S: 25 + 1 + 24 = 50
    jmp DISP

H1_a2: nop [24]
H1_a1: nop [24]
H1_a0: nop [31]
    nop [14]
    set pins, 0 [31]        ; low M: 32 + 18 + 1 + 24 = 75
    nop [17]
    jmp DISP

H2_a2: nop [24]
H2_a1: nop [24]
H2_a0: nop [31]
    nop [14]
    set pins, 0 [31]        ; low L: 32 + 32 + 11 + 1 + 24 = 100
    nop [31]
    nop [10]
    jmp DISP

tramp:
    ljmp POST               ; 2

DISP:
    skip !flag 2            ; 1
    jmp tramp               ; 1
ND:                         ; next data group (Y > 0 here)          24 ticks to EMIT
    mov isr, null           ; 1
    out x, 1                ; bit 1 is always a payload bit
    in x, 1
    jmp y--, b2             ; 3
b2: jmp !y, p2
    out x, 1
    in x, 1
    jmp y--, b3             ; 4
p2: in null, 1              ; pad bit: 0
    set flag, 1 [1]         ; 4 (p == 2)
b3: jmp !y, p3
    out x, 1
    in x, 1
    jmp y--, ck             ; 4
p3: in null, 1
    set flag, 0 [1]         ; 4 (p >= 1)
ck: mov x, crc              ; A
    mov x, x + isr          ; A + v
    mov crc, x
    mov crc, crc swap       ; V = B, H = A'
    mov x, x + crc          ; B + A'
    mov crc, x
    mov crc, crc swap       ; V = A', H = B'      7
    jmp !y, last
    jmp EMIT [1]            ; 3
last:
    set flag, 2 [1]         ; 3: the data is done
EMIT:
    set pins, 1
    mov pc, isr
