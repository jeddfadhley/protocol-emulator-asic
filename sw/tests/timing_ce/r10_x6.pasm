.program r10_x6
; Judge 3, round 10 (class A, x6): a constant pin write under data control, then a
; wait on that pin. Flagged since round 10: the write runs while the two copies differ.
; equal-length TX-data branch picks X; `mov pins, x`; the wait reads pin 0 back
    pull
    out y, 1
    jmp !y, a
    set x, 1
    jmp b
a:  set x, 0
    nop
b:  mov pins, x
    wait 1 gpio 0
    set pins, 1
h:  jmp h
