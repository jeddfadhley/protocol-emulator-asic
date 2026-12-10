.program r10_x10
; Judge 3, round 10 (class A, x10): a constant pin write under data control, then a
; wait on that pin. Flagged since round 10: the write runs while the two copies differ.
; any-edge wait on a set pin toggled under a data skip
    set pins, 0
    skip pin
    set pins, 1
    wait any edge 4
    set pins, 0
h:  jmp h
