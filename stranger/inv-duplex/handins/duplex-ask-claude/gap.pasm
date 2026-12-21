; Gap timer, engine 1, CLKDIV 0. Watches LINE and times how long it has been
; high since its last rise, whoever made it:
; flag 0 at 3000 samples, flag 1 at 10000; both cleared when LINE falls.
.program gap
.wrap_target
start:
    clr flag, 0
    clr flag, 1
    wait 1 pin 0
    mov isr, null
    set x, 1
    in x, 5
    set x, 14
    in x, 5
    set x, 27
    in x, 5
    mov x, isr              ; 1499
a:  jmp pin, a1
    jmp start
a1: jmp x--, a
    set flag, 0
    mov isr, null
    set x, 3
    in x, 5
    set x, 13
    in x, 5
    set x, 12
    in x, 5
    mov x, isr              ; 3500
b:  jmp pin, b1
    jmp start
b1: jmp x--, b
    set flag, 1
    wait 0 pin 0
.wrap
