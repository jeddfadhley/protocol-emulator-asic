.program dsi
; IN_BASE = 8 (ui_in[0]), 2,000 clocks/tick, left shift, autopush at 8.
.wrap_target
    wait 0 edge 0 [28]      ; falling midpoint of the start bit
    set x, 7
data_bit:
    wait any edge 0         ; arm 30 ticks after the previous midpoint
    in pins, 1              ; second half is the data bit
    jmp x--, data_bit [27]  ; IN + JMP take 29 ticks, plus the WAIT tick
.wrap
