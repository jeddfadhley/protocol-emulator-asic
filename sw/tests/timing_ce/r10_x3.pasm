.program r10_x3
; Judge 3, round 10 (class A, x3): a constant pin write under data control, then a
; wait on that pin. Flagged since round 10: the write runs while the two copies differ.
; host X, changed under a data skip, written to pins by mov (X is "not data"); wait reads it back
    set x, 0
    skip pin
    set x, 1
    mov pins, x
    wait 1 gpio 0
    set pins, 1
h:  jmp h
