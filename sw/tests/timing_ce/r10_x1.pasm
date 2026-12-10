.program r10_x1
; Judge 3, round 10 (class A, x1): a constant pin write under data control, then a
; wait on that pin. Flagged since round 10: the write runs while the two copies differ.
; a data skip cancels a constant `set pins`; the wait reads that set pin back
    set pindirs, 1
    skip pin
    set pins, 1
    wait 1 gpio 4
    set pins, 0
h:  jmp h
