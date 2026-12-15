; TURNSTILE receiver, engine 0, CLKDIV 0 (one tick = one clock = one sample).
;
; LINE = ui_in[0] = chip pin 8: IN_BASE = 8, so "pin 0" / "pins" bit 0 is LINE.
; SHIFT: IN shifts left, no autopush, CRC_IN on; CRCPOLY = 0x0100 (x^8 + 1,
; left-justified): one CRC step with bit b is c = rotl8(c) ^ b in CRC[15:8],
; so a 0 bit then a byte's 8 bits is exactly the spec's c = rotl(c) ^ byte.
; (Only 1-bit INs feed the CRC, so "in null, 8" and "in y, 5" do not.)
; TIMEOUT = 340: an edge wait that sees no edge for that long ends the
; message (trap to "gap", about 370 samples after the last edge).
;
; Registers:
;   X    time stamp of the last edge (~TIME, taken exactly D = 26 ticks after
;        each edge's wait completes), then the measured interval
;   Y    symbols still to come in this byte (3..0), temp at a byte's end
;   OSR  constant -25 (0xFFE7): threshold step, and a source of a 1 bit
;   ISR  the byte being received: a 0 bit, then 4 symbols of 2 bits
;   CRC  V = running check value c, H = c before the current byte
;   flag 0  the last complete byte equalled the check value before it (K ok)
;   flag 1  the last edge was a TURN (T) edge
;   flag 2  a timing error in this message (interval too long, T then T)
;   flag 3  at least 2 bytes complete; flag 4  at least 1 byte complete
;
; Each edge: X = interval - 26 (the stamp is taken 26 ticks after the
; edge), minus 25 twice: negative -> T (interval < 76); minus 25 twice
; more: negative -> A (< 126); else B (and >= 176 is an error).
; Every path through an edge takes exactly 26 ticks to its stamp.
;
; Pushed words (RX FIFO -> DMA channel 0 -> packet RAM):
;   byte << 8     one per received byte (the check byte K too)
;   0x0001        end of message, all checks passed
;   0x0003        end of message with an error (bad K, partial byte, timing)
;
; Page 0: start, end of message, per-message init. Page 1: the edge loop.

.trap gap

    set x, 24
    mov osr, ~x                 ; OSR = ~24 = -25
    jmp init

; ---- end of a message: no edge for TIMEOUT ticks ----
gap:
    set x, 3
    jmp x!=y, bad               ; Y != 3: the symbols did not end on a byte
    set x, 1
    skip flag 0
    set x, 3                    ; K did not match
    skip !flag 2
    set x, 3                    ; timing error
    skip flag 3
    set x, 3                    ; fewer than 2 bytes (K alone)
emit:
    mov isr, x
    push noblock
init:
    clr flag, 0
    clr flag, 1
    clr flag, 2
    clr flag, 3
    clr flag, 4
    mov isr, null
    set y, 11
    in y, 5
    set y, 2
    in y, 3
    in null, 8                  ; ISR = 0x5A00
    mov crc, isr
    mov crc, crc swap           ; H = 0x5A00
    mov crc, isr                ; V = 0x5A00
    mov isr, null
    in null, 1                  ; first byte's 0 bit: V = rotl(0x5A)
    set y, 3
    wait 1 pin 0                ; START edge (a rise)
    ljmp stamp [23]             ; 1 + 24 ticks: stamp 26 ticks after the edge
bad:
    set x, 3
    jmp emit

; fill the rest of page 0 (never executed)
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
    nop
    nop
    nop

; ---- one edge (page 1) ----
stamp:
    mov x, ~time                ; offset 26
waitE:
    wait any edge 0 timeout     ; offset 0
    mov x, x + time             ; 1: X = interval - 26
    mov x, x + osr              ; 2
    mov x, x + osr              ; 3: interval - 76
    skip !xneg                  ; 4
    jmp isT                     ; 5
    mov x, x + osr              ; 6
    mov x, x + osr              ; 7: interval - 126
    skip !xneg                  ; 8
    jmp isA                     ; 9
    in pins, 1                  ; 10 B: direction bit (the new level)
    in osr, 1                   ; 11    interval bit 1
    mov x, x + osr              ; 12
    mov x, x + osr              ; 13: interval - 176
    skip xneg                   ; 14
    set flag, 2                 ; 15 interval too long for B
common:
    clr flag, 1                 ; 16 this edge was data
    jmp y--, notend             ; 17
    in null, 8                  ; 18 byte end: ISR = byte << 8
    mov x, isr                  ; 19
    push noblock                ; 20
    clr flag, 0                 ; 21
    mov crc, crc swap           ; 22 V = c before this byte, H = c now
    mov y, crc                  ; 23
    skip x!=y                   ; 24
    set flag, 0                 ; 25 byte == c before it
    mov x, ~time                ; 26 stamp
    mov crc, crc swap           ; 27 V = c now, H = c before
    mov y, crc                  ; 28
    mov crc, crc swap           ; 29
    mov crc, y                  ; 30 V = H = c now
    in null, 1                  ; 31 next byte's 0 bit
    set y, 3                    ; 32
    skip !flag 4                ; 33
    set flag, 3                 ; 34 a second byte is complete
    set flag, 4                 ; 35 a byte is complete
    jmp waitE                   ; 36 (wait from 37; next edge >= 42 later)
notend:
    jmp stamp [7]               ; 18..25
isA:
    in pins, 1                  ; 10 A: direction bit
    in null, 1                  ; 11    interval bit 0
    jmp common [3]              ; 12..15
isT:
    skip !flag 1                ; 6
    set flag, 2                 ; 7 two T intervals in a row
    set flag, 1                 ; 8
    jmp stamp [16]              ; 9..25
