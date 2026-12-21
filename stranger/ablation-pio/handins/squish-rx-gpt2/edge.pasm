.program edge
; DATA on GPIO 8. Dispatch on uio[5:4] sampled after each flip.
; 00 reference or snap, 01 first flip, 10 data bit.
    jmp watch
    jmp first
    jmp bit
    jmp bad

watch:
    jmp pin, high
    wait 1 gpio 8 [4]
    jmp pin, rise [5]
    jmp bad
rise:
    jmp pin, rising
    jmp bad
rising:
    set flag, 0 [11]        ; edge + 12
    jmp pin, classify       ; still high at +24
    jmp bad
high:
    wait 0 gpio 8 [4]
    jmp pin, bad [5]
    jmp pin, bad
    set flag, 0 [11]
    jmp pin, bad
classify:
    mov osr, pins           ; edge + 25
    out pc, 2

first:
    set pins, 0
    set x, 7
    set y, 16
    jmp watch
bit:
    set pins, 0             ; uio[6] = a legal byte boundary
    jmp x--, watch
    set x, 7
    jmp y--, complete
bad:
    set flag, 7
    jmp bad
complete:
    set pins, 1
    jmp watch
