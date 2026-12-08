.program branch
.side_set 1
    pull side 1
    out x, 16 side 1
    jmp !x, zero side 1
    set pins, 1 side 1
    jmp joined side 1
zero:
    set pins, 0 side 1
    nop side 1                 ; same cost as the jump above
joined:
    nop side 1 [3]
.wrap_target
park: nop side 0
.wrap
