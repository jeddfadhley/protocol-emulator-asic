; squish-rx, engine 1: bits -> bytes -> words for the host.
; Words: 0x100 | byte     one byte of the message
;        0x200            the message is over and was good
;        0x300            the message is over and had an error
; No word is 0, so a read of the empty FIFO (0) tells the host "nothing yet".
; Y = bytes still allowed, OSR count = bits of this byte (PULL_THRESH 8),
; ISR = 1 followed by the bits so far. Flags: see symbols.pasm.
.program squish_bytes
message:
    set y, 16
byte:
    mov osr, null
    set x, 1
    mov isr, x
bit:
    wake flag 2
    wait 1 flag 0
    skip !flag 2
    jmp over
    set x, 0
    skip !flag 1
    set x, 1
    in x, 1
    out null, 1
    jmp !osre, bit
    push
    jmp y--, byte
    set flag, 5             ; a 17th byte
    jmp byte
over:
    skip !flag 4            ; first: engine 0 sets it again for the next message
    set flag, 5             ; ended on a wall, or no reference symbol
    clr flag, 2
    mov x, y
    set y, 16
    skip x!=y
    set flag, 5             ; no whole byte
    mov x, isr
    set y, 1
    skip x==y
    set flag, 5             ; not a multiple of 8 bits
    set x, 2
    skip !flag 5
    set x, 3
    mov isr, null
    in x, 2
    in null, 8
    push
    clr flag, 5
    jmp message
