.program r10_x8
; Judge 3, round 10 (class A, x8): a constant pin write under data control, then a
; wait on that pin. Flagged since round 10: the write runs while the two copies differ.
.side_set 1
; R10-8: x1 with side-set (same instruction every tick, but one copy's `set pins` is cancelled)
    set pindirs, 1 side 0
    skip pin       side 0
    set pins, 1    side 0
    wait 1 gpio 4  side 0
    nop            side 1
h:  jmp h          side 0
