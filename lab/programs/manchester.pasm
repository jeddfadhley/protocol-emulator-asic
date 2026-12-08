.program manchester
.side_set 1
    pull side 1
    set x, 7 side 1
bits:
    out y, 1 side 1
    mov pins, y side 1 [2]     ; first half, three ticks
    mov pins, ~y side 1        ; second half includes jump + next OUT
    jmp x--, bits side 1
    nop side 1                 ; complete the final half-bit
.wrap_target
park: nop side 0
.wrap
