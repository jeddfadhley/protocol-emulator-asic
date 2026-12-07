.program lfast_tx
; LFAST frame transmitter (NRZ, one data line, MSB first), as sigrok's
; lfast decoder reads it:
;   sync 0xA84B (16 bits) | header (8 bits: size[3] type[4] cts[1])
;   | payload (1/4/8/12/16/32/64/36 bytes, from header size) | sleep bit 0
; The line idles low; the first sync bit (1) gives the decoder its bit time.
;
; One bit = 10 ticks. CLKDIV = 0 at 50 MHz: 5 Mbit/s (LFAST's slow mode).
; Config: out_base = set_base = DATA pin, out_count = 1, set_count = 1,
; MSB-first shifting (no out_right), AUTOPULL with PULL_THRESH = 16.
; TX words: per frame, the bytes header, p0, p1, ... packed two per word
; (first byte in [15:8]); the last word of a frame padded. The firmware
; sends the sync pattern itself, reads the payload size from the header
; and counts the bits itself.
;
; Size dispatch: X = bitrev(word0), so X[2:0] = bitrev3(size); ISR =
; X[2:0] * 2 + 1 is the table slot. Each slot leaves Y = header+payload
; bits - 1 = 32 h + 7 (built as two 5-bit fields in ISR), or 15 for size 0.

    jmp frame                   ; 0: entry after restart
; ---- table, slot 2r+1 for r = bitrev3(size) --------------------------
    set y, 15                   ; 1:  r0 = size 0: 8 + 8 bits - 1
    jmp send                    ; 2
    set x, 4                    ; 3:  r1 = size 4: 16 bytes, 135 = 4*32+7
    jmp common                  ; 4
    set x, 2                    ; 5:  r2 = size 2: 8 bytes, 71
    jmp common                  ; 6
    set x, 16                   ; 7:  r3 = size 6: 64 bytes, 519
    jmp common                  ; 8
    set x, 1                    ; 9:  r4 = size 1: 4 bytes, 39
    jmp common                  ; 10
    set x, 8                    ; 11: r5 = size 5: 32 bytes, 263
    jmp common                  ; 12
    set x, 3                    ; 13: r6 = size 3: 12 bytes, 103
    jmp common                  ; 14
    set x, 9                    ; 15: r7 = size 7: 36 bytes, 295
    jmp common                  ; 16

common:                         ; Y = X * 32 + 7
    mov isr, null
    in x, 5
    set y, 7
    in y, 5
    mov y, isr
    jmp send

.wrap_target
frame:                          ; line idle (low): timing here is free
    pull block                  ; word 0: header byte in [15:8]
    mov x, ::osr                ; X[2:0] = header bits 7,6,5 reversed
    set y, 1
    mov isr, null
    in x, 3
    in y, 1                     ; ISR = 2 * bitrev3(size) + 1
    mov pc, isr

send:                           ; sync 1010 1000 0100 1011, 10 ticks a bit
    set pins, 1 [9]
    set pins, 0 [9]
    set pins, 1 [9]
    set pins, 0 [9]
    set pins, 1 [9]
    set pins, 0 [31]            ; 4 zero bits: 32 ...
    nop [7]                     ; ... + 8 ticks
    set pins, 1 [9]
    set pins, 0 [19]
    set pins, 1 [9]
    set pins, 0 [9]
    set pins, 1 [19]            ; the last two sync bits
bitloop:                        ; header and payload, MSB first
    out pins, 1 [8]
    jmp y--, bitloop
    set pins, 0 [9]             ; sleep bit: 0 = no sleep request
    set x, 31                   ; idle gap of about 32 bits, so the
gap:                            ; decoder's end-of-frame timeout fires
    jmp x--, gap [9]            ; before the next sync
.wrap
