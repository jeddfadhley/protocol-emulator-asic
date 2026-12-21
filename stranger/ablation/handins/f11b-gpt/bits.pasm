.program bits
; Engine 0, one clock per tick. Y counts remaining bytes, OSR shifts
; the current FIFO word, ISR low byte holds the running check.
; Flag 3 starts the announce. For each request (flag 1), set flag 0
; for a one. Engine 1 clears flag 0 after sampling. Flag 2 marks EOF.

.wrap_target
    pull
    mov y, osr
    out null, 12            ; only the low four length bits go on the wire
    set x, 13               ; 0xFF advanced over N's four implicit zero bits
    mov isr, x              ; FF -> CF -> AF -> 6F -> DE
    set x, 14
    in x, 4
    set flag, 3

next_bit:
    wait 1 flag 1
    out x, 1
    skip !xodd
    set flag, 0

    in isr, 8               ; duplicate c so xneg can test bit 7
    mov x, isr
    skip !flag 0
    mov x, ~x               ; sign = c[7] XOR input
    skip xneg
    jmp shift_zero

; Feedback one means ((c XOR 0x18) << 1) | 1.
; Complementing c[4:3] adds +24, +8, -8, -24 for 00, 01, 10, 11.
    mov x, isr
    mov x, x + x
    mov x, x + x
    mov x, x + x            ; c[4] in sign
    skip !xneg
    jmp high
    mov x, x + x            ; c[3] in sign
    skip xneg
    set x, 24
    skip !xneg
    set x, 8
    jmp add_mask
high:
    mov x, x + x
    skip xneg
    set x, 7
    skip !xneg
    set x, 23
    mov x, ~x               ; -8 or -24
add_mask:
    mov x, x + isr
    mov isr, x
    set x, 1
    in x, 1
    jmp advance
shift_zero:
    in null, 1
advance:
    jmp !osre, next_bit
    jmp y--, next_byte

    mov osr, isr            ; serialize the low byte, no further feedback
    out null, 8
check_bit:
    wait 1 flag 1
    out x, 1
    skip !xodd
    set flag, 0
    jmp !osre, check_bit
    set flag, 2
    wait 0 flag 2
.wrap

next_byte:
    pull
    out null, 8
    jmp next_bit
