.program n3
; same root as n1, through `wake`: the wait ends in one run and never in the other
    mov y, x
    jmp x--, l1
l1: skip pin
    mov y, x
    wake x==y
    wait 1 flag 1
    set pins, 1
    set pins, 0
h:  jmp h
