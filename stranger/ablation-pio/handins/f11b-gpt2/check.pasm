.program check
; CRC-8 remainder lives on loopback pins 15:8. With IN_BASE=8
; pin 7 (the next input bit) rotates to bit 15 of PINS.
.wrap_target
start_again:
    wait 1 flag 2
    jmp pin, update
    ; Start at FF advanced over the four leading zero bits of byte N.
    set x, 27
    mov isr, x
    set x, 6
    in x, 3
    mov pins, isr [4]   ; DE
    ; Four strobes 512 clocks apart, first 510 clocks after request.
    set y, 3
period:
    set x, 15
timer:
    jmp x--, timer [30]
    set flag, 4 [13]
    jmp y--, period
    jmp start_again
update:
    mov osr, pins
    out x, 1
    out null, 7
    out y, 1
    jmp x!=y, feedback
    mov isr, pins
    in null, 1
    jmp store
feedback:
    ; old bits 6:5, complemented 4:3, unchanged 2:0, then a 1
    out isr, 2
    out x, 2
    mov x, ~x
    in x, 2
    in pins, 3
    mov x, ~null
    in x, 1
store:
    mov pins, isr
.wrap
