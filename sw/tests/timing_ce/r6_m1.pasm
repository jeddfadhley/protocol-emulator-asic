.program m1
; round-5 root again, through the ISR: ISR holds host X, X is decremented, a data
; skip then copies the new X into ISR (or not). Same symbol "X0", no k entry for ISR.
    mov isr, x
    jmp x--, l1
l1: skip pin
    mov isr, x
    mov y, isr
    jmp x!=y, c
    nop [7]
c:  set pins, 1
    set pins, 0
h:  jmp h
