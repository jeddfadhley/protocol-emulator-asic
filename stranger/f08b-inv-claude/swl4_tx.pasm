; SWL-4 (Strobe-Width Latch) sender, engine 0, CLKDIV 0 (1 tick = 1 clock = 1 sample).
;
; Pins: SET_BASE 0, SET_COUNT 1 -> STB (uio[0]);
;       OUT_BASE 1, OUT_COUNT 3 -> D0, D1, D2 (uio[1..3]).
; SHIFT: shift left (MSB first), AUTOPULL, PULL_THRESH 16, CRC_IN.
; CRCPOLY = 0x0100: with the check c in CRC[15:8] (CRC[7:0] = 0), one
; `in v, 1` does c = rotl8(c) ^ v at bit 0, so feeding 0 then b7..b0 gives
; c = rotl8(c) ^ b, the spec's rotate-XOR step.
;
; Host words per message (TX FIFO, via DMA): B (number of data bytes), then
; the data bytes packed two per word, first byte in bits 15..8.
;
; Y = nibbles still to send after the one being prepared (2B+1 at the first).
; Y odd  -> high nibble (start of a byte: rotate the check first)
; Y == 1 -> high nibble of the check byte: OSR <- CRC.
;
; Timing (samples), per nibble: data change T, rise T+30, fall T+30+W
; (W = 40 short, 80 long), next data change at fall+30, next rise fall+60.

.wrap_target
msg:
    pull block                  ; length word (waits here between messages)
    out y, 16                   ; Y = B, OSR now empty (next OUT autopulls)
    mov y, y + y                ; 2B
    set x, 1
    mov y, y + x                ; Y = 2B + 1
    mov crc, null
    in x, 1                     ; check init 0xA5 = 1010 0101, fed MSB first
    in null, 1
    in x, 1
    in null, 1
    in null, 1
    in x, 1
    in null, 1
    in x, 1                     ; CRC = 0xA500
prep:                           ; fall + 15
    set x, 1
    skip x!=y
    mov osr, crc                ; Y == 1: the check byte goes out next
    mov x, y
    skip !xodd
    in null, 1                  ; Y odd: new byte, rotate the check (c = rotl c)
    out x, 1                    ; nibble bit 3 (autopulls a new data word when empty)
    in x, 1                     ; ... into the check
    jmp !x, short
long:                           ; fall + 24
    out x, 1                    ; bit 2
    in x, 1
    out x, 1                    ; bit 1
    in x, 1
    out x, 1                    ; bit 0
    in x, 1                     ; ISR[2:0] = D2 D1 D0
    mov pins, isr      [29]     ; T = fall + 30: data change
    set pins, 1        [31]     ; T + 30: STB rise (R)
    nop                [31]     ; R + 32
    nop                [15]     ; R + 64
    set pins, 0        [13]     ; R + 80: STB fall (F), long pulse
    jmp y--, prep               ; F + 14
    jmp end            [14]     ; F + 15 (last nibble only)
short:                          ; fall + 24
    out x, 1
    in x, 1
    out x, 1
    in x, 1
    out x, 1
    in x, 1
    mov pins, isr      [29]     ; T: data change
    set pins, 1        [31]     ; T + 30: rise (R)
    nop                [7]      ; R + 32
    set pins, 0        [13]     ; R + 40: fall (F), short pulse
    jmp y--, prep               ; F + 14
    jmp end            [14]     ; F + 15
end:
    mov pins, null              ; F + 30: D0..D2 back to 0
    set x, 31
gap:
    jmp x--, gap       [11]     ; 32 x 12 = 384 more ticks of STB low
.wrap                           ; then msg: next rise >= F + 475 after the last fall
