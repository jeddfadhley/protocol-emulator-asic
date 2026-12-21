.program readings
; IN of one bit also updates parity. Other INs don't. OSR holds
; the unread codes, terminated by an extra cut followed by zeros.
frame:
    mov crc, null
    mov isr, null
    set y, 9
codes:
    wait 1 flag 0
    in pins, 1
    jmp y--, codes
    set x, 3
    in x, 2
    in null, 4
    mov osr, isr
    clr flag, 5
    set x, 31                 ; artificial predecessor, far from any reading
save_previous:
    mov crc, crc swap
    mov crc, x
    mov crc, crc swap
    mov isr, null
    set y, 3
anchor:
    wait 1 flag 0
    in pins, 1
    jmp y--, anchor
    mov x, isr
    skip flag 5
    jmp check_cut

    ; Even stretch. Subtract its net change from the right anchor,
    ; then replay it forwards so every reading goes to DMA in order.
    mov isr, osr
scan:
    out y, 2
    jmp !y, subtract_negative
    jmp y--, nonnegative
nonnegative:
    jmp !y, scan
    jmp y--, positive_or_cut
positive_or_cut:
    jmp !y, subtract_positive
    mov osr, isr
    jmp check_cut
subtract_positive:
    jmp x--, scan
    jmp scan
subtract_negative:
    set y, 1
    mov x, x + y
    jmp scan

check_cut:
    ; Reject if (current - previous + 1) mod 65536 is 0, 1 or 2.
    mov isr, x
    mov crc, crc swap
    mov y, ~crc
    mov crc, crc swap
    mov y, y + x
    set x, 2
    mov y, y + x
    skip x<y
    jmp reject
    mov x, isr
emit:
    set y, 16
    skip x<y
    jmp reject
    mov isr, x
    push
    out y, 2
    jmp !y, decrease
    jmp y--, flat_or_more
flat_or_more:
    jmp !y, emit
    jmp y--, up_or_cut
up_or_cut:
    ljmp !y, increase
    ljmp cut
decrease:
    jmp x--, emit
reject:
    set flag, 6
    jmp reject
increase:
    set y, 1
    mov x, x + y
    ljmp emit
cut:
    mov y, osr
    jmp !y, parity
    skip flag 5
    jmp next_even
    clr flag, 5
    ljmp save_previous
next_even:
    set flag, 5
    ljmp save_previous
parity:
    wait 1 flag 0
    in pins, 1
    mov x, crc
    ljmp !x, good
    ljmp reject
good:
    set flag, 1
    wait 1 flag 2
    ljmp frame
