; xx1527 / EV1527 remote-control encoder transmitter (rc_encode decoder, "xx1527").
; One unit U = 8 ticks. Bit 0: high U, low 3U. Bit 1: high 3U, low U.
; After 24 bits: sync = high U, low 31U. The line idles low.
; Data: autopull, LSB first (out_right), PULL_THRESH = 8: each TX word carries
; 8 bits in its low byte; three words make one 24-bit frame (A0..A19, K0..K3).
; Pin: SET_BASE = data pin, SET_COUNT = 1.
.program rc_tx
.wrap_target
    set y, 23               ; 24 bits per frame
bitloop:
    out x, 1                ; 1   low (tail of previous low / sync)
    set pins, 1   [6]       ; 7   high
    jmp !x, zero            ; 1   high (8 = U for a 0)
    nop           [15]      ; 16  high (24 = 3U for a 1)
    set pins, 0   [5]       ; 6   low
    jmp y--, bitloop        ; 1   low  (+ out = 8 = U)
    jmp sync                ; 1   low  (last bit: 6+1+1 = 8)
zero:
    set pins, 0   [5]       ; 6   low
    nop           [15]      ; 16  low
    jmp y--, bitloop        ; 1   low  (+ out = 24 = 3U)
    nop                     ; 1   low  (last bit: 6+16+1+1 = 24)
sync:
    set pins, 1   [7]       ; 8   high (U)
    set pins, 0   [4]       ; 5   low
    set x, 29               ; 1   low
syncl:
    jmp x--, syncl [7]      ; 30*8 = 240 low  (+ set y + out = 248 = 31U)
.wrap
