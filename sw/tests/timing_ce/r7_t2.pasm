.program t2
; known hole 1 reached through the MAC: busy time set by a host value parked in ISR
    mov isr, x
    jmp x--, l1
l1: skip pin
    mov isr, x
    mput mac.run, isr
    mput mac.pa, y
    set pins, 1
    set pins, 0
h:  jmp h
