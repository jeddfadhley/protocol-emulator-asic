.program pack
.side_set 1
; X = -2 - D, Y = digits left in this FIFO word minus one.
; Side-set on uio[0] selects bit processing (1) or frame check (0).
    set x, 1             side 1
    mov x, ~x            side 1
    set pins, 2          side 1
new:
    set y, 6             side 1
    in y, 2              side 1      ; FIFO prefix 10
digit:
    wait 1 flag 0        side 1
    mov osr, ~pins       side 1
    out null, 14         side 1
    jmp pin, marker      side 1
    in pins, 2           side 1
    out pins, 1          side 1 [1]  ; inverted MSB on uio[1]
    set flag, 1          side 1 [12]
    out pins, 1          side 1 [1]
    set flag, 1          side 1
    jmp x--, count       side 1
count:
    jmp y--, digit       side 1 [1]
    push                 side 1
    jmp new              side 1

marker:
    out y, 1             side 1      ; first marker must be 4 or 5
    jmp !y, bad          side 1
    wait 1 flag 0        side 1
    mov osr, ~x          side 1      ; D+1 must be 00...00 nnnn 11
    out y, 10            side 1
    jmp y--, bad         side 1
    out y, 4             side 1
    jmp !y, bad          side 1      ; nnnn must be nonzero
    mov pins, x          side 0 [2]  ; only X[1:0]=00 permits acceptance
    jmp flush            side 0
bad:
    set pins, 1          side 0 [2]
flush:
    set flag, 1          side 0 [15]
    in pins, 1           side 0      ; uio[3] holds the combined verdict
    push                 side 1
