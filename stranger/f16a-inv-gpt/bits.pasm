; Engine 0, one clock per tick. BIT is stable while READY is set.
; Engine 1 clears READY after reading each bit, and DONE during END.
.program bits
.define BIT 0
.define READY 1
.define DONE 2

.wrap_target
    ; Seed the left-justified CRC-12 anew for every frame.
    set x, 5
    set y, 10
    in x, 4
    in y, 4
    in x, 4
    in null, 4
    mov crc, isr

    ; Build the header from two raw FIFO words. Y counts data bytes.
    pull
    in osr, 4
    pull
    mov y, osr
    in y, 4
    mov osr, isr
    jmp align_byte
next_byte:
    pull
align_byte:
    out null, 8          ; discard top half, only OUT of 1 feeds CRC
body_bit:
    out x, 1
    skip !xodd
    set flag, BIT
    set flag, READY
    wait 0 flag READY
    clr flag, BIT
    jmp !osre, body_bit
    jmp y--, next_byte

    ; This snapshot stays intact as the live CRC continues shifting.
    mov osr, crc
    set y, 11
crc_bit:
    out x, 1
    skip !xodd
    set flag, BIT
    set flag, READY
    wait 0 flag READY
    clr flag, BIT
    jmp y--, crc_bit

    ; Hold BIT at zero in case a prefix still needs completion.
    set flag, DONE
    wait 0 flag DONE
.wrap
