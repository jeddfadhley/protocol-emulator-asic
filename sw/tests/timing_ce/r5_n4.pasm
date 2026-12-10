.program n4
; n1 with side-set: the stronger claim (same instruction on every tick) fails too
.side_set 1
    mov y, x        side 0
    jmp x--, l1     side 0
l1: skip pin        side 0
    mov y, x        side 0
    jmp x!=y, c     side 0
    nop             side 0 [7]
c:  nop             side 1
h:  jmp h           side 0
