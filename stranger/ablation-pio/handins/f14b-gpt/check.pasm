.program check
; To TX on loopback pins 8..15: n, n data bytes, then the check.
; Flag 0 announces a stable byte. Flag 1 releases the bus for reuse.
.wrap_target
    pull
    mov pins, osr
    set flag, 0
    wait 1 flag 1
    out x, 16           ; n, leaving OSR empty
    in x, 8             ; ISR high byte = initial check
    jmp x--, data       ; n >= 1, X counts remaining bytes after this one

data:
    pull ifempty        ; one FIFO word for each two data bytes
    mov pins, osr
    set flag, 0
    wait 1 flag 1

    ; Duplicate c so bits 7..14 are c7,c0,...,c6 in increasing order.
    ; With right shifts, bit 7 thus visits rotl8(c,1) LSB first.
    in null, 8
    mov y, isr
    in y, 8
    in y, 8
    set y, 7
bit:
    mov pins, isr
    jmp pin, invert     ; loopback pin 15 = bit 7 of ISR
    in osr, 1
    jmp advance
invert:
    mov pins, ~osr
    in pins, 1          ; loopback pin 8 = complement of current data bit
advance:
    out null, 1
    jmp y--, bit
    jmp x--, data       ; high ISR byte now holds the next check

    in null, 8
    mov pins, isr
    set flag, 0
    wait 1 flag 1
.wrap
