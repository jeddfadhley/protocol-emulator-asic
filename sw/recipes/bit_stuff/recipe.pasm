.program bit_stuff
.side_set 1
.wrap_target
frame:
    pull block       side 1
    set y, 5         side 1
bit:
    out x, 1         side 0
    mov pins, x      side 0
    skip xodd        side 0
    set y, 6         side 0
    jmp y--, count   side 0
count:
    jmp !y, stuff    side 0
check:
    jmp !osre, more  side 1
    jmp frame        side 1 [4]
more:
    jmp bit          side 1 [4]
stuff:
    set y, 5         side 1 [5]
    nop              side 0
    set pins, 0      side 0 [3]
    jmp check        side 0
.wrap
