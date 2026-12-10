.program ce5
; `jmp !x, top` at word 63: target 0, next word 64. _needs() compares only the low
; 6 bits, calls the jump a no-op, and stops tracking X, so the data in X looks host-set.
top:
    pull block
    out x, 16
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
    nop
    nop
    nop
    nop
    nop
    jmp !x, top
    set pins, 1
    set pins, 0
h:  jmp h
