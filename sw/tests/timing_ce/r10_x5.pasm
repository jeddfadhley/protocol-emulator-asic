.program r10_x5
; Judge 3, round 10 (class A, x5): a constant pin write under data control, then a
; wait on that pin. Flagged since round 10: the write runs while the two copies differ.
; open drain: a data skip cancels a constant `set pindirs`; wait on the released line
    set pins, 0
    set pindirs, 1
    skip pin
    set pindirs, 0
    wait 1 gpio 4
    set pins, 1
h:  jmp h
