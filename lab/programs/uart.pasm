.program uart
.side_set 1
    pull side 1
    set x, 7 side 1
    set pins, 0 side 1 [7]     ; start bit, 8 ticks
bits:
    out pins, 1 side 1 [6]     ; LSB first
    jmp x--, bits side 1
    set pins, 1 side 1 [7]     ; stop bit
.wrap_target
park: nop side 0
.wrap
