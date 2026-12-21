; Engine 2: bits -> 3-bit cells, padding to an even number of cells.
;   in:  flag 0 bit valid, flag 1 bit, flag 2 end
;   out: flag 3 cell valid (engine 1 clears it), flags 4,5,6 = v bits 2,1,0
;        flag 7 alone = start a message; flag 7 with flag 3 = message over
; X = 1 once the bits have ended; Y = parity of the cells sent (0 = even).
.program grouper
.wrap_target
    set y, 0
    set x, 3
drop:                       ; the 4 high bits of N's byte are not on the wire
    wait 1 flag 0
    jmp x--, drop
    set x, 0
    set flag, 7             ; start the announce
cell:
    wait 0 flag 3  [31]     ; engine 1 took the last cell (and has read 4-6)
    wait 1 flag 0
    skip !flag 2
    jmp end0
    skip flag 1
    clr flag, 4
    skip !flag 1
    set flag, 4
    wait 1 flag 0
    skip !flag 2
    jmp end1
    skip flag 1
    clr flag, 5
    skip !flag 1
    set flag, 5
    wait 1 flag 0
    skip !flag 2
    jmp end2
    skip flag 1
    clr flag, 6
    skip !flag 1
    set flag, 6
post:
    set flag, 3
    mov y, ~y
    jmp !x, cell
    wait 0 flag 3  [31]
end0:
    jmp !y, done            ; even number of cells: complete
    clr flag, 4             ; else pad: a whole cell, 2 bits or 1 bit of zeros
end1:
    clr flag, 5
end2:
    clr flag, 6
    set x, 1
    jmp post
done:
    clr flag, 2
    set flag, 7
    set flag, 3             ; message over
    wait 0 flag 3
    wait 0 flag 7
.wrap
