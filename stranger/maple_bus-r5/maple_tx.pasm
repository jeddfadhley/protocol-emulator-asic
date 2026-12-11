; Maple bus frame transmitter, engine 0, CLKDIV 0 (1 tick = 20 ns at 50 MHz).
;
; Pins: SET_BASE 0, SET_COUNT 2: "set pins, v" drives SDCKA = v[0] (pin 0) and
; SDCKB = v[1] (pin 1). Pins change only on a "set pins"; no side-set is used.
; SHIFT: IN_RIGHT (for the checksum move), CRC_OUT; CRCPOLY = 0x0100 (an 8-bit
; CRC with polynomial x^8 + 1, left-justified, init 0): after the frame's bytes
; are fed MSB first, CRC[15:8] = XOR of all bytes = the Maple checksum.
;
; TX FIFO per frame (fed by DMA): N (the length field), then the header and data
; words as 16-bit halves in wire order: (N<<8|src), (dst<<8|cmd), w>>16, w&0xFFFF, ...
;
; Every bit is 25 ticks (500 ns) from clock fall to clock fall. The fall is at
; tick 0 of an E (even bit, SDCKA clocks) or O (odd bit, SDCKB clocks) entry;
; the "mid" write (old clock line <- next bit, old data line <- 1) is at tick 11
; (E) or 13 (O). The code position carries the current bit's value.

.wrap_target
idle:
    pull block                  ; N (number of data words)
    out y, 16
    mov y, y + y
    set x, 1
    mov y, y + x                ; Y = 2N + 1 halves still to pull after the first
    mov crc, null
    clr flag, 0                 ; flag 0: checksum already loaded
    pull block                  ; first half of the header (N, src)
; ---- start pattern: A falls, B pulses low 4 times, A rises
    set pins, 2      [12]       ; A falls (B high)
    set x, 3
spulse:
    set pins, 0      [12]       ; B falls
    set pins, 2      [11]       ; B rises
    jmp x--, spulse             ; B high 13 ticks
    set pins, 3                 ; A rises (r)
    out x, 1         [11]       ; bit 0 (fed to the CRC)
    jmp !x, s0                  ; r+13
    jmp e1           [11]       ; r+14: B stays 1; E1 at r+26
s0:
    set pins, 1      [10]       ; r+14: B <- 0 (bit 0 = 0)
    jmp e0                      ; E0 at r+26

; ---- even bit: SDCKA falls, SDCKB holds the bit
e1:
    set pins, 2                 ; t0: A falls, B = 1
    jmp eb                      ; t1
e0:
    set pins, 0      [1]        ; t0: A falls, B = 0
eb:
    out x, 1         [7]        ; t2: next (odd) bit
    jmp !x, em0                 ; t10
    set pins, 3      [12]       ; t11: A <- 1 (next bit), B <- 1 (next clock)
    jmp o1                      ; t24 -> o1 at t25
em0:
    set pins, 2      [12]       ; t11: A <- 0 (next bit), B <- 1
    jmp o0                      ; t24

; ---- odd bit: SDCKB falls, SDCKA holds the bit
o1:
    set pins, 1                 ; t0: B falls, A = 1
    jmp ob                      ; t1
o0:
    set pins, 0      [1]        ; t0: B falls, A = 0
ob:
    jmp !osre, oa               ; t2: bits left in the OSR
    jmp !y, onw                 ; t3: no halves left
    pull block                  ; t4
    jmp y--, oh      [5]        ; t5 (Y > 0 here, always jumps) -> oh at t11
oa:
    jmp oh           [7]        ; t3 -> oh at t11
ock:                            ; t6: load the checksum, 8 bits, into the OSR
    mov isr, crc                ; ISR = CS00
    in null, 8                  ; ISR = 00CS (IN_RIGHT)
    mov osr, isr                ; OSR = 00CS, count 0
    out null, 8                 ; OSR = CS00, count 8: 8 bits left
    set flag, 0                 ; t10
oh:
    out x, 1                    ; t11: next (even) bit
    jmp !x, om0                 ; t12
    set pins, 3      [10]       ; t13: B <- 1 (next bit), A <- 1 (next clock)
    jmp e1                      ; t24 -> e1 at t25
om0:
    set pins, 1      [10]       ; t13: B <- 0, A <- 1
    jmp e0                      ; t24

onw:                            ; t4: OSR empty, no halves left
    skip flag 0                 ; checksum already sent: end of frame
    jmp ock                     ; t5 -> ock at t6
; ---- end pattern: B low (it clocked the last bit), A pulses low twice, B rises
    nop              [6]        ; t6: keep 260 ns from B's last fall
    set pins, 1      [12]       ; t13: A <- 1, B = 0
    set x, 1
epulse:
    set pins, 0      [12]       ; A falls
    set pins, 1      [11]       ; A rises
    jmp x--, epulse
    set pins, 3      [20]       ; B rises; idle gap before the next frame
.wrap
