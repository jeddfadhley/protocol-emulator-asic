; rc_encode transmitter, xx1527 (EV1527-style) line coding.
; One frame = 24 bits (A0..A19, K0..K3), each 4a long, then a sync bit
; (high a, low ~32a). a = 8 ticks.
;   bit 0: high a,  low 3a
;   bit 1: high 3a, low a
; Data: OSR LSB first (out_right), autopull, pull_thresh 12: the host sends
; two 12-bit words per frame (bits 0-11, then bits 12-23).
; Config: set_base = set pin, set_count = 1. The line idles low; an empty
; FIFO stalls the `out` with the line low (between frames).
.wrap_target
    set y, 23                   ; 24 bits
bitloop:
    out x, 1                    ; low: 1 tick
    set pins, 1         [6]     ; high: 7
    jmp !x, zero                ; high: 8 = a
    nop                 [15]    ; high: 24 = 3a
    set pins, 0         [5]     ; low: 6
    jmp y--, bitloop            ; low: 7 (+1 for the out = 8 = a)
    jmp sync                    ; last bit: low 8 = a
zero:
    set pins, 0         [15]    ; low: 16
    nop                 [5]     ; low: 22
    jmp y--, bitloop            ; low: 23 (+1 for the out = 24 = 3a)
    nop                         ; last bit: low 24 = 3a
sync:
    set pins, 1         [7]     ; sync high: 8 = a
    set pins, 0         [31]    ; sync low: 32
    set x, 5            [31]    ; 64
lowloop:
    jmp x--, lowloop    [31]    ; 6 * 32 = 192 -> 256, +1 set y, +1 out = 258
.wrap
