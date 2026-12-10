.program ce2
; pulse width = a pin read; side-set on every tick
.side_set 1
.wrap_target
    mov x, pins   side 0
hi: jmp x--, hi   side 1
.wrap
