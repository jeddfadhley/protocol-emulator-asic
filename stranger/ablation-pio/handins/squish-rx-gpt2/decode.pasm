.program decode
.side_set 1
; The reference and a mandatory snap both have code 4.
; Side-set pulses uio[5] for a data bit. The ISR pushes each byte.
.wrap_target
reference:
    wait 1 flag 1   side 0
    mov osr, pins   side 0
    out y, 5        side 0
    set x, 4        side 0
    jmp x!=y, bad   side 0
next:
    mov x, y        side 0
    wait 1 flag 1   side 0
    mov osr, pins   side 0
    out y, 5        side 0
    jmp x--, test   side 0
test:
    jmp x!=y, other side 0
    mov osr, ~null  side 0
    in osr, 1       side 1 [15]
    jmp !y, reference side 0
    jmp next        side 0
other:
    jmp y--, dec    side 0
dec:
    jmp y--, test0  side 0
test0:
    jmp x!=y, endtest side 0
    mov osr, pins   side 0
    out y, 5        side 0
    in null, 1      side 1 [15]
    set x, 8        side 0
    jmp x!=y, next  side 0
    jmp reference   side 0
endtest:
    set x, 14       side 0
    jmp x!=y, bad   side 0
    jmp pin, finish side 0
bad:
    set flag, 7     side 0
    jmp bad         side 0
finish:
    mov isr, ~null  side 0
    push            side 0
.wrap
