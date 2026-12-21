; Engine 1. ISR holds the low eight CRC bits. No CRC hardware.
.program crc
init:
    ; Start from FF advanced through the four implicit zero bits of N.
    ; The successive states under polynomial 31 hex are CF, AF, 6F, DE.
    set x, 13
    mov isr, x
    set x, 14
    in x, 4
.wrap_target
    wait 1 flag 0
    jmp pin, init           ; during check transmission, reseed for next N
    mov osr, isr
    out null, 8
    out x, 1                ; old bit 7
    mov isr, null
    in pins, 1              ; incoming bit on pin 10
    mov y, isr
    jmp x!=y, feedback
    out isr, 7
    in null, 1              ; just shift
    jmp publish
feedback:
    ; Shift, complement new bits 5 and 4, and append a one at bit 0.
    out isr, 2              ; old 6:5
    out x, 2
    mov x, ~x
    in x, 2                 ; inverted old 4:3
    out x, 3
    in x, 3                 ; old 2:0
    set x, 1
    in x, 1
publish:
    mov pins, isr           ; running check on pins 9:2
.wrap
