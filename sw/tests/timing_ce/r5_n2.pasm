.program n2
; X = ~X and Y = ::Y are both "H" and, before any data decision, k = 0.
    mov x, ~x
    mov y, ::y
    skip pin
    mov y, x
    jmp !y, c
    nop [7]
c:  set pins, 1
    set pins, 0
h:  jmp h
