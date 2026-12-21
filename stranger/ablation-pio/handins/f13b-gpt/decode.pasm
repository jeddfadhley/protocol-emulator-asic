.program decode
; Two codewords per pull, high first. During postprocessing the
; otherwise unconnected logical pin 15 is a one-bit loopback bus.
start:
    pull
    mov isr, ~null      ; sentinel, count zero
.wrap_target
word:
    mov x, osr
    mov osr, x          ; reset count even for the second codeword
    set y, 0
data:
    out pins, 1
    set flag, 0
    jmp pin, flip
    jmp next
flip:
    mov y, ~y
next:
    jmp !osre, data      ; threshold 4
    jmp !y, even
    mov osr, ~osr
even:
    mov y, osr          ; parity bits normalized by parity(n)
    mov osr, y
parity:
    out pins, 1
    set flag, 1 [8]
    jmp !osre, parity
    wait 1 flag 2
    jmp pin, repair
    mov osr, x
    out y, 4
    jmp append
repair:
    mov osr, ~y
    out y, 4
    mov osr, ::y
    out y, 4
append:
    in y, 4             ; autopush at eight bits
    mov osr, x
    out null, 8
    mov y, isr          ; nonzero until autopush
    jmp !y, start
.wrap
