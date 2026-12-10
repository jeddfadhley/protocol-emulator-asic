.program m5
; m1 through `wake`: the wait ends at once in one run and waits for the flag in the other
    mov isr, x
    jmp x--, l1
l1: skip pin
    mov isr, x
    mov y, isr
    wake x==y
    wait 1 flag 1
    set pins, 1
    set pins, 0
h:  jmp h
