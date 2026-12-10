.program r10_x7
; Judge 3, round 10 (x7): not a new hole, kept as a check. Equal-length data branches
; set or clear the same flag on the same tick. Flagged (a flag change in one copy only).
; set vs clr of the same flag on the same tick in equal-length data branches
    jmp pin, a
    set flag, 1
    jmp b
a:  clr flag, 1
    nop
b:  wait 1 flag 1
    set pins, 1
h:  jmp h
