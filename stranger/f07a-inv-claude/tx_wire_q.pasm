; TRITOGGLE wire Q (engine 2, SET_BASE 1, SET_COUNT 1). The program
; position is the wire level. Toggle on flag 1; while high, also on the
; homing flag 5.
.wrap_target
    wait 1 flag 1
    set pins, 1
    wake flag 5
    wait 1 flag 1
    set pins, 0
.wrap
