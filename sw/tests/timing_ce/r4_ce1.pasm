.program ce1
; a data bit picks ~X or ::X (both "H"); the paths re-join on the same tick; then a "host" branch on X
.wrap_target
    pull block
    out y, 1
    jmp !y, a
    mov x, ~x
    jmp b
a:  mov x, ::x
    nop
b:  set y, 0
    jmp !x, c
    nop [7]
c:  set pins, 1
    set pins, 0
.wrap
