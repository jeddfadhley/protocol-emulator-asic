.program m2
; same root, read through `mov pc, isr`
    mov isr, x
    jmp x--, l1
l1: skip pin
    mov isr, x
    mov pc, isr
    nop
    nop
    nop
    nop
    nop
    set pins, 1
    set pins, 0
h:  jmp h
