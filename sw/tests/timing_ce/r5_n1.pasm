.program n1
; Y = X, then X = X-1: both still carry the host symbol "X0". A data skip then
; cancels (or not) a second `mov y, x`. Same ticks either way; the tool merges.
    mov y, x
    jmp x--, l1
l1: skip pin
    mov y, x
    jmp x!=y, c
    nop [7]
c:  set pins, 1
    set pins, 0
h:  jmp h
