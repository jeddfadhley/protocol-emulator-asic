; Engine 1: CRC-8 (0x2F) of the whole frame, check byte included, as the
; remainder c of the bit string divided by x^8+x^5+x^3+x^2+x+1.
; ISR[7:0] = c. A symbol makes v = c:m1:m0; twice, the top bit is taken off
; and, if it was 1, the next 8 bits are XORed with 0x2F.
; A good frame leaves c = 0; the first 4U of the closing flag comes as one
; more symbol 3, so at the flag c = 3 and the whole ISR is 0x0303 (= Y, constant).
; Pin 4 = 1: the frame that just ended has a good check byte.
; OUT and IN shift left, IN_BASE = 0, JMP_PIN = 3, PULL_THRESH = 16.
.program crc
flagged:
    mov x, isr
    mov isr, null
    set pins, 0
    jmp x!=y, sym
    set pins, 1
.wrap_target
sym:
    wait 1 flag 1
    jmp pin, flagged
    in pins, 2
    mov osr, isr
    out null, 6             ; OSR count 6 (+ 9 = 15: a second bit follows)
    jmp bit
more:
    out x, 1
    in x, 1
    mov osr, isr
    out null, 7             ; OSR count 7 (+ 9 = 16: done)
bit:
    out x, 1
    jmp !x, plain
    out x, 2                ; XOR 0010 1111, piece by piece
    in x, 2
    out x, 1
    mov x, ~x
    in x, 1
    out x, 1
    in x, 1
    out x, 4
    mov x, ~x
    in x, 4
    jmp next
plain:
    out x, 8
    in x, 8
next:
    jmp !osre, more
.wrap
