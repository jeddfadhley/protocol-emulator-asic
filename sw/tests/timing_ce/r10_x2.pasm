.program r10_x2
; Judge 3, round 10 (class A, x2): a constant pin write under data control, then a
; wait on that pin. Flagged since round 10: the write runs while the two copies differ.
; equal-length data branches write different constants to the set pin; the wait reads it back
    set pindirs, 1
    jmp pin, a
    set pins, 0
    jmp b
a:  set pins, 1
    nop
b:  wait 1 gpio 4
    set pins, 0
h:  jmp h
