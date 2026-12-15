; TRITOGGLE wire P (engine 1, SET_BASE 0, SET_COUNT 1). The program
; position is the wire level. Toggle on flag 0; while high, also on the
; homing flag 4. Engine 0 raises flag 0 three ticks before flag 1, so this
; engine waits 2 ticks more than the Q engine: both wires move together.
.wrap_target
    wait 1 flag 0
    nop [2]
    set pins, 1
    wake flag 4
    wait 1 flag 0
    nop [2]
    set pins, 0
.wrap
