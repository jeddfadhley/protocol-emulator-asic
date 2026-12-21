; Engine 0: symbols to bytes, holds back the last byte (the check byte), and
; closes each frame with a verdict word.
; X = the last byte, not yet pushed (0 = none), Y = symbols still to come - 1.
; To the host: 0x100 | byte for each payload byte, then an end word below
; 0x100 whose bit 4 is 1 for a good frame. No word is 0 (an empty FIFO reads 0).
; IN_BASE = 0, JMP_PIN = 3.
.program bytes
.wrap_target
reset:
    set x, 1
    mov isr, x              ; the 0x100 tag, 8 bits early
    set x, 0
    set y, 3
sym:
    wait 1 flag 0
    jmp pin, flagged
    in pins, 2
    jmp y--, sym
    mov osr, isr            ; a byte is complete: push the one before it
    mov isr, x
    jmp !x, first
    push
first:
    set y, 1
    mov isr, y
    set y, 3
    mov x, osr
    jmp sym
flagged:
    jmp !x, reset           ; no byte yet: opening flag or idle
    set x, 2                ; the flag's first 4U came as one extra symbol
    jmp x!=y, bad           ; not a whole number of bytes
    mov isr, null       [15] ; engine 1 decides meanwhile
    in pins, 5              ; pin 4: the CRC verdict; pin 3 is 1
    jmp end
bad:
    mov isr, x              ; 2: bit 4 is 0
end:
    push
.wrap
