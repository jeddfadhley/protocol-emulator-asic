.program symbols
; Engine 1. X at WAIT is ~(TIME two ticks after the last edge).
; ISR is -5p-2 for normal data. OSR saves the new timestamp.
.define START 0
.define BIT 1
.define ONE 2
.define FIXED 3
.define LONG 4
.define END 5
.define ERROR 7

.wrap_target
arm:
    mov x, osr
    wake txdata
    wait any edge 0
    mov x, x + time         ; +1, X = spacing d - 2 (mod 65536)
    mov osr, ~time          ; +2
    skip !txdata
    jmp ending
    skip !flag LONG
    jmp new_idle
    skip !flag FIXED
    jmp reference

    mov x, x + isr          ; d - 5p - 4
    set y, 3
    skip x>=y
    jmp longer
    set y, 10
    mov x, x + y            ; d - 5p + 6
    set y, 3
    skip x<y
    jmp outside
    clr flag, ONE
    set flag, BIT
    set y, 5
    mov y, y + isr
    mov isr, y
    set x, 20
    mov x, ~x
    mov x, x + x            ; -42 at the lower wall
    jmp x!=y, arm
wall:
    set flag, FIXED
    .wrap

longer:
    set flag, ONE
    set flag, BIT
    set y, 4
    mov y, ~y
    mov y, y + isr
    mov isr, y
    set x, 20
    mov x, x + x
    mov x, ~x
    mov x, x + x            ; -82 at the upper wall
    jmp x!=y, arm
    jmp wall

reference:
    set y, 28
    mov y, y + y
    mov y, ~y
    mov x, x + y            ; d - 59
    set y, 3
    skip x<y
    jmp bad
    clr flag, FIXED
    set y, 30
    mov y, ~y
    mov y, y + y            ; -62 for p = 12
    mov isr, y
    jmp arm

new_idle:
    skip !flag FIXED
    jmp bad
first:
    set flag, START
    jmp wall
bad:
    set flag, ERROR
ending:
    ljmp tail
outside:
    ljmp check_gap
check_gap:
    ; (d - 5p + 6) + ~( -5p - 2 ) = d + 7.
    mov y, ~isr
    mov x, x + y
    jmp x--, gap
gap:
    set y, 16
    mov y, y + y
    mov y, y + y
    mov y, y + y
    mov y, y + y
    skip x>=y              ; d + 6 >= 256
    jmp fault
    ljmp first

tail:
    ; TX contains the host marker's offset from a hypothetical flip
    ; just past the last sample. LONG also covers an all-still capture.
    skip !flag FIXED
    jmp fault
    skip !flag LONG
    jmp close
    pull
    set y, 31
    mov y, y + y
    mov y, y + y
    mov y, y + y
    mov y, y + osr
    skip x>=y
    jmp fault
close:
    set flag, END
    set flag, START
stop:
    jmp stop
fault:
    set flag, ERROR
    jmp stop
