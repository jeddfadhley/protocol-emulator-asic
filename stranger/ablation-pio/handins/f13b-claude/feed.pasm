; Engine 1: codeword feeder and byte assembler.
; TX: one word = two codewords (first in [15:8], n3 first). Autopull 16.
; RX: one word = the byte of the two corrected nibbles. Autopush 8.
; OUT_BASE = 0 (1 pin), JMP_PIN = 0 (own output), IN_BASE = 4 (engine 2's
; answer). Sends n3 n2 n1 n0 on pin 0, then p3..p0, each XOR the parity of
; the received nibble; flag 1 = bit valid, flag 2 = answer valid.
.program weave_feed
.wrap_target
    set y, 0
    set x, 3
l1: out pins, 1 [3]
    jmp pin, one
    jmp go
one:
    mov y, ~y               ; Y = parity of n (0 or 0xFFFF)
go: set flag, 1 [15]
    jmp x--, l1
    jmp !y, even
    set y, 3
i1: out x, 1                ; odd parity: send p inverted
    mov pins, ~x [3]
    set flag, 1 [15]
    jmp y--, i1
    jmp fin
even:
    set y, 3
q1: out pins, 1 [3]
    set flag, 1 [15]
    jmp y--, q1
fin:
    wait 1 flag 2 [3]
    in pins, 4
.wrap
