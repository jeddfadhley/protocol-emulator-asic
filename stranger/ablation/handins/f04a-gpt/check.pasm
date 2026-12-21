.program check
; X has the running remainder in bits 15..8. Y counts down the
; remaining pairs, including the transmitted check byte.
ready:
    wait 1 flag 4
    clr flag, 2
    clr flag, 5
    mov x, null
    set y, 17
    mov y, y + y
    mov y, y + y
next:
    ; Save the remainder while timing out missing strobes.
    mov isr, x
    mov osr, ~null
    out x, 8
poll:
    skip !flag 2
    jmp event
    jmp x--, poll
    jmp error
event:
    clr flag, 2
    skip !flag 5
    jmp abort
    mov x, isr
    skip !flag 3
    jmp finish
    jmp y--, pair
error:
    set flag, 7
invalid:
    set flag, 6
abort:
    clr flag, 5
    clr flag, 4
    jmp ready
finish:
    clr flag, 3
    jmp !x, length
    jmp invalid
length:
    ljmp validate
pair:
    ; The top two bits XOR the received pair select feedback
    ; 00, 2F, 5E or 71. Neither tap reaches bit 7 in one shift.
    mov osr, x
    skip !flag 0
    mov x, ~x
    skip xneg
    jmp lower
    out null, 1
    mov x, osr
    skip !flag 1
    mov x, ~x
    skip xneg
    jmp mask_5e
    ljmp mask_71
lower:
    out null, 1
    mov x, osr
    skip !flag 1
    mov x, ~x
    skip xneg
    jmp plain
    ljmp xor_2f
plain:
    out null, 1
    mov x, osr
    jmp next
mask_5e:
    ljmp xor_5e

; PAD
    nop
    nop
    nop
    nop
    nop
    nop
    nop
mask_71:
    out null, 1
    out isr, 1
    out x, 3
    mov x, ~x
    in x, 3
    out x, 3
    in x, 3
    mov x, ~null
    in x, 1
    jmp justify
xor_5e:
    out null, 1
    out isr, 1
    out x, 1
    mov x, ~x
    in x, 1
    out x, 1
    in x, 1
    out x, 4
    mov x, ~x
    in x, 4
    in null, 1
    jmp justify
xor_2f:
    out null, 1
    out isr, 2
    out x, 1
    mov x, ~x
    in x, 1
    out x, 1
    in x, 1
    out x, 4
    mov x, ~x
    in x, 4
justify:
    in null, 8
    mov x, isr
    ljmp next
validate:
    ; Y must be a multiple of four in 0..60.
    mov osr, y
    out x, 10
    jmp !x, enough
    ljmp invalid
enough:
    out y, 4
    out x, 2
    jmp !x, aligned
    ljmp invalid
aligned:
    mov y, ~y
    set x, 17
    mov x, x + y
    mov isr, x
    push
    ljmp ready
