.program a7
    mov isr, ~x
    skip pin
    mov isr, ::x
    mov y, isr
    mov x, ~x
    jmp x!=y, c
    nop [7]
c:  set pins, 1
    set pins, 0
h:  jmp h
