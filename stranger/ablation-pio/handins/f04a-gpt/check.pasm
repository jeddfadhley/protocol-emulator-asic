.program check
; CRC in OSR[15:8]. Feed the check byte too, testing for zero residue.
start:
    set y, 8           ; subtract a check byte from the bit count
.wrap_target
next:
    wait 1 flag 0
    jmp pin, one
    out x, 1
    jmp !x, count
    jmp feedback
one:
    mov isr, null
    in pins, 1
    mov x, isr
    jmp !x, finish
    out x, 1
    jmp x--, count
feedback:
    ; Invert the groups selected by 0010 1111 after the shift.
    out isr, 2
    out x, 1
    mov x, ~x
    in x, 1
    out x, 1
    in x, 1
    out x, 4
    mov x, ~x
    in x, 4
    in null, 8
    mov osr, isr
count:
    jmp y--, next
.wrap
finish:
    ; Verify both the remainder and byte alignment. OUT leaves OSR zero.
    out isr, 8
    in y, 3
    mov x, isr
    jmp !x, good
    set flag, 7
good:
    ; Payload bits minus one. Bits 15:7 indicate under/overflow,
    ; 6:3 are payload bytes minus one, 2:0 are 111 on a whole byte.
    mov isr, ~y
    push
    jmp start
