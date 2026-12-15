; T55xx reader -> tag downlink ("write") as sigrok's t55xx decoder reads it.
;
; The data pin carries the 125 kHz field as a square wave; a "gap" is the
; field switched off (pin held low). Bits are the field-on stretches between
; gaps: ~23.5 field clocks (FC) for 0, ~54.5 FC for 1. Gaps are ~25 FC.
;
; CLKDIV = 199 at 50 MHz: one tick = 200 clocks = half a carrier period
; (2 ticks = 1 FC). Every carrier instruction flips the side-set pin.
;
; Host feeds per frame: word0 = (number of bits - 1), then the bits MSB first,
; 16 per word (autopull, threshold 16; unused tail bits are dropped by the
; next frame's explicit pull).
.program t55xx_write
.side_set 1

.wrap_target
idle:                               ; carrier until the host has a frame
    skip !txdata    side 0
    jmp frame       side 1
.wrap
frame:
    pull            side 0          ; start gap begins (pin low)
    out y, 16       side 0          ; y = bits - 1
bitloop:                            ; gap: 50 ticks of low from the last edge
    out x, 1        side 0
    jmp !x, zero    side 0
    set x, 27       side 0
    mov x, x + x    side 0          ; 54 -> 55 periods: 109 ticks = 54.5 FC
    jmp gapc        side 0
zero:
    set x, 23       side 0          ; 24 periods: 47 ticks = 23.5 FC
    nop             side 0 [1]
gapc:
    nop             side 0 [15]
    nop             side 0 [15]
    nop             side 0 [11]
carrier:
    nop             side 1
    jmp x--, carrier side 0
    jmp y--, bitloop side 0
; final gap, then a >64 FC trailer of carrier so the decoder ends the frame
fin:
    nop             side 0 [15]
    nop             side 0 [15]
    nop             side 0 [15]
    set x, 31       side 1
    mov x, x + x    side 0          ; 62
    mov x, x + x    side 1          ; 124 -> 125 periods of carrier
trail:
    nop             side 0
    jmp x--, trail  side 1
    jmp idle        side 0
