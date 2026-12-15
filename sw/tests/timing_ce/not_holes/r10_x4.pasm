.program r10_x4
; Judge 3, round 10 (x4): not a hole. The data moves nothing on the model.
.side_set 1
; R10-4: side-set on an annulled instruction? and wait on side pin
    set pindirs, 1 side 0
    skip pin       side 0
    nop            side 1
    wait 1 gpio 7  side 0
    set pins, 1    side 0
h:  jmp h          side 0
