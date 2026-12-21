.program edges
; Track both polarities. The first level is idle, even if it is high.
    jmp pin, falling
.wrap_target
rising:
    set x, 7
    wait 1 gpio 8
check_high:
    jmp pin, held_high     ; +1, 3, ..., 15
error:
    set flag, 5
    jmp error
held_high:
    jmp x--, check_high
    jmp pin, high_strobe   ; +17
    jmp error
high_strobe:
    set flag, 0            ; +18, align decoder
    set flag, 1            ; +19, align validator
    jmp pin, high21        ; +20
    jmp error
high21:
    jmp pin, high22
    jmp error
high22:
    jmp pin, high_ok
    jmp error
high_ok:
    set flag, 4            ; +23, unconfirmed tail
falling:
    set x, 7
    wait 0 gpio 8
check_low:
    jmp pin, error
    jmp x--, check_low
    jmp pin, error
    set flag, 0
    set flag, 1
    jmp pin, error
    jmp pin, error
    jmp pin, error
    set flag, 4
.wrap
